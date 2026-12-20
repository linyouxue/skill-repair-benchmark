package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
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
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final int TASK_EVENT_SUBMIT = 0;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssizeSeconds = params.getInt("sesssize", 600);
        final long sessionGapMillis = sesssizeSeconds * 1_000L;

        if (taskInput == null && taskEvents == null) {
            throw new IllegalArgumentException("Missing required argument: task_input");
        }
        if (jobInput == null && jobEvents == null) {
            throw new IllegalArgumentException("Missing required argument: job_input");
        }
        if (outputPath == null && out == null) {
            throw new IllegalArgumentException("Missing required argument: output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskStream =
                env.addSource(taskSourceOrTest(new TaskEventCsvSource(taskInput))).name("task-events");

        DataStream<JobEvent> jobStream =
                env.addSource(jobSourceOrTest(new JobEventCsvSource(jobInput))).name("job-events");

        DataStream<Tuple2<Long, Long>> longestStagePerJob =
                taskStream
                        .filter(ev -> ev.getEventType() == TASK_EVENT_SUBMIT)
                        .connect(jobStream.filter(LongestSessionPerJob::isJobTerminal))
                        .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                        .process(new LongestStageOnJobTerminal(sessionGapMillis))
                        .name("longest-stage-per-job");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalFileSink(outputPath));

        longestStagePerJob
                .map(Tuple2::toString)
                .addSink(sink)
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static boolean isJobTerminal(JobEvent event) {
        int t = event.getEventType();
        // Terminal states in the trace format.
        return t == 3 /*FAIL*/ || t == 4 /*FINISH*/ || t == 5 /*KILL*/;
    }

    private static final class LongestStageOnJobTerminal
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long sessionGapMillis;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> jobEndTs;
        private transient ValueState<Boolean> done;

        private LongestStageOnJobTerminal(long sessionGapMillis) {
            this.sessionGapMillis = sessionGapMillis;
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
            jobEndTs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTs", Long.class));
            done = getRuntimeContext().getState(new ValueStateDescriptor<>("done", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent event, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Boolean alreadyDone = done.value();
            if (alreadyDone != null && alreadyDone) {
                return;
            }

            long ts = event.getTimestampMillis();
            Long endTs = jobEndTs.value();
            if (endTs != null && ts > endTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Long curCount = currentStageCount.value();

            long newCount;
            if (lastTs == null || (ts - lastTs) >= sessionGapMillis) {
                newCount = 1L;
            } else {
                newCount = (curCount == null ? 0L : curCount) + 1L;
            }

            long max = maxStageCount.value() == null ? 0L : maxStageCount.value();
            if (newCount > max) {
                max = newCount;
            }

            lastSubmitTs.update(ts);
            currentStageCount.update(newCount);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Boolean alreadyDone = done.value();
            if (alreadyDone != null && alreadyDone) {
                return;
            }

            if (jobEndTs.value() != null) {
                return;
            }

            long endTs = event.getTimestampMillis();
            jobEndTs.update(endTs);
            ctx.timerService().registerEventTimeTimer(endTs);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Boolean alreadyDone = done.value();
            if (alreadyDone != null && alreadyDone) {
                return;
            }

            Long endTs = jobEndTs.value();
            if (endTs == null || timestamp != endTs) {
                return;
            }

            long max = maxStageCount.value() == null ? 0L : maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            done.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTs.clear();
        }
    }

    private static final class TaskEventCsvSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is required when no test source is injected");
            }

            long maxTimestamp = Long.MIN_VALUE;
            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(openPossiblyGz(path), StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }

                    TaskEvent event = TaskEvent.fromCsv(line);
                    long ts = event.getTimestampMillis();
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, ts);
                        if (ts > maxTimestamp) {
                            maxTimestamp = ts;
                            // Use ts-1 to allow multiple events with the same timestamp.
                            ctx.emitWatermark(new Watermark(ts - 1L));
                        }
                    }
                }
            }

            synchronized (ctx.getCheckpointLock()) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class JobEventCsvSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is required when no test source is injected");
            }

            long maxTimestamp = Long.MIN_VALUE;
            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(openPossiblyGz(path), StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }

                    JobEvent event = JobEvent.fromCsv(line);
                    long ts = event.getTimestampMillis();
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, ts);
                        if (ts > maxTimestamp) {
                            maxTimestamp = ts;
                            ctx.emitWatermark(new Watermark(ts - 1L));
                        }
                    }
                }
            }

            synchronized (ctx.getCheckpointLock()) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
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

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException(
                        "output is required when no test sink is injected");
            }

            Path outPath = Paths.get(outputPath);
            Path parent = outPath.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer =
                    new BufferedWriter(
                            new OutputStreamWriter(new FileOutputStream(outputPath, false), StandardCharsets.UTF_8));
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
                writer = null;
            }
        }
    }
}
