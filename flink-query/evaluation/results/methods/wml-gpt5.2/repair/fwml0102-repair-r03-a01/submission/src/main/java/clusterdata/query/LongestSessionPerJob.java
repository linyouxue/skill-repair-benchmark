package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException(
                    "Missing required parameters: task_input, job_input, output");
        }

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> taskEventsStream =
                env.addSource(taskSourceOrTest(new TaskEventCsvGzSource(taskInput)))
                        .name("task-events-source")
                        .setParallelism(1);

        DataStream<JobEvent> jobEventsStream =
                env.addSource(jobSourceOrTest(new JobEventCsvGzSource(jobInput)))
                        .name("job-events-source")
                        .setParallelism(1);

        // Timestamps are in microseconds in the trace.
        WatermarkStrategy<TaskEvent> taskWm =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestamp);

        WatermarkStrategy<JobEvent> jobWm =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestamp);

        // Assign watermarks BEFORE filtering, so task watermarks advance with all task events.
        DataStream<TaskEvent> taskTimed = taskEventsStream.assignTimestampsAndWatermarks(taskWm);
        DataStream<TaskEvent> taskSubmits =
                taskTimed.filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT).name("task-submit-filter");

        DataStream<JobEvent> jobTimed = jobEventsStream.assignTimestampsAndWatermarks(jobWm);

        long gapMicros = sesssize * 1_000_000L;

        DataStream<Tuple2<Long, Long>> longestStagePerFinishedJob =
                taskSubmits
                        .keyBy(e -> e.jobId)
                        .connect(jobTimed.keyBy(e -> e.jobId))
                        .process(new LongestStageOnJobTermination(gapMicros))
                        .name("longest-stage-per-job");

        DataStream<String> formatted =
                longestStagePerFinishedJob
                        .map(t -> "(" + t.f0 + "," + t.f1 + ")")
                        .name("format-output");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink =
                (SinkFunction<String>) sinkOrTest(new LocalTextSink(outputPath));
        formatted.addSink(sink).name("output-sink").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /** Reads a single gzipped (or plain) CSV file of task events. */
    private static final class TaskEventCsvGzSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        private TaskEventCsvGzSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader br =
                    new BufferedReader(new InputStreamReader(openPossiblyGz(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(event);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Reads a single gzipped (or plain) CSV file of job events. */
    private static final class JobEventCsvGzSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        private JobEventCsvGzSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader br =
                    new BufferedReader(new InputStreamReader(openPossiblyGz(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(event);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static InputStream openPossiblyGz(String path) throws IOException {
        InputStream in = new BufferedInputStream(new FileInputStream(path));
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    /**
     * Keeps track of session-like stages (SUBMIT bursts) per job, and emits a single output
     * when the job terminates (FINISH/KILL/FAIL/LOST).
     */
    private static final class LongestStageOnJobTermination
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTimerTs;

        private LongestStageOnJobTermination(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTimerTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("finishTimerTs", Long.class));
        }

        @Override
        public void processElement1(TaskEvent e, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long ts = ctx.timestamp();
            if (ts == null) {
                ts = e.timestamp;
            }

            Long finishTs = finishTimerTs.value();
            if (finishTs != null && ts > finishTs) {
                // Ignore task submits after a known job termination timestamp.
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Long curCount = currentStageCount.value();
            if (curCount == null) {
                curCount = 0L;
            }

            if (curCount == 0L) {
                // Start first stage.
                curCount = 1L;
            } else {
                long diff = (lastTs == null) ? Long.MAX_VALUE : (ts - lastTs);
                if (diff > gapMicros) {
                    // New stage begins; close previous one.
                    updateMax(curCount);
                    curCount = 1L;
                } else {
                    curCount += 1L;
                }
            }

            lastSubmitTs.update(ts);
            currentStageCount.update(curCount);
        }

        @Override
        public void processElement2(JobEvent e, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (!e.isTerminal()) {
                return;
            }

            Long ts = ctx.timestamp();
            if (ts == null) {
                ts = e.timestamp;
            }

            Long existing = finishTimerTs.value();
            if (existing == null || ts < existing) {
                if (existing != null) {
                    ctx.timerService().deleteEventTimeTimer(existing);
                }
                finishTimerTs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long finishTs = finishTimerTs.value();
            if (finishTs == null || finishTs != timestamp) {
                return;
            }

            Long curCount = currentStageCount.value();
            if (curCount == null) {
                curCount = 0L;
            }
            updateMax(curCount);

            Long maxCount = maxStageCount.value();
            if (maxCount == null) {
                maxCount = 0L;
            }
            out.collect(Tuple2.of(ctx.getCurrentKey(), maxCount));

            // Clear all state for this job.
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTimerTs.clear();
        }

        private void updateMax(long candidate) throws Exception {
            Long max = maxStageCount.value();
            if (max == null || candidate > max) {
                maxStageCount.update(candidate);
            }
        }
    }

    /** Simple sink that writes exactly one local text file (parallelism must be 1). */
    private static final class LocalTextSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalTextSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path p = Paths.get(outputPath);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer =
                    Files.newBufferedWriter(
                            p,
                            StandardCharsets.UTF_8,
                            StandardOpenOption.CREATE,
                            StandardOpenOption.TRUNCATE_EXISTING,
                            StandardOpenOption.WRITE);
        }

        @Override
        public void invoke(String value, Context context) throws Exception {
            writer.write(value);
            writer.newLine();
        }

        @Override
        public void close() throws Exception {
            if (writer != null) {
                writer.flush();
                writer.close();
            }
        }
    }
}
