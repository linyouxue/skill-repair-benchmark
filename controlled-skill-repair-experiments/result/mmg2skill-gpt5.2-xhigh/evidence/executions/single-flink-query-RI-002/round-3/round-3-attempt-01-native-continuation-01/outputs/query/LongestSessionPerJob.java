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
import org.apache.flink.streaming.api.datastream.KeyedStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {


    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);

        // sesssize is in seconds; default 600 seconds = 10 minutes.
        final int sesssize = params.getInt("sesssize", 600);
        final long inactivityGapMicros = sesssize * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> taskStream = env.addSource(
                taskSourceOrTest(new TaskEventSource(taskInput)),
                "task-events");
        DataStream<JobEvent> jobStream = env.addSource(
                jobSourceOrTest(new JobEventSource(jobInput)),
                "job-events");

        DataStream<TaskEvent> submits = taskStream
                .filter(e -> e != null && e.eventType == TaskEvent.EVENT_SUBMIT);

        DataStream<JobEvent> terminalJobs = jobStream
                .filter(e -> e != null && e.isTerminalEvent());

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, ignoredTs) -> event.timestamp);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, ignoredTs) -> event.timestamp);

        KeyedStream<TaskEvent, Long> keyedSubmits = submits
                .assignTimestampsAndWatermarks(taskWatermarks)
                .keyBy(e -> e.jobId);

        KeyedStream<JobEvent, Long> keyedTerminalJobs = terminalJobs
                .assignTimestampsAndWatermarks(jobWatermarks)
                .keyBy(e -> e.jobId);

        DataStream<Tuple2<Long, Integer>> longestStage = keyedSubmits
                .connect(keyedTerminalJobs)
                .process(new LongestStagePerJobProcessFunction(inactivityGapMicros));

        DataStream<String> formatted = longestStage
                .map(t -> "(" + t.f0 + "," + t.f1 + ")");

        formatted
                .addSink((SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /**
     * Source that reads a single (possibly gzipped) CSV file of task events.
     */
    public static class TaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is required");
            }

            try (InputStream in = openPossiblyGzipped(path);
                 BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    TaskEvent e = TaskEvent.fromCsvLine(line);
                    if (e == null) {
                        continue;
                    }
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(e);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /**
     * Source that reads a single (possibly gzipped) CSV file of job events.
     */
    public static class JobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is required");
            }

            try (InputStream in = openPossiblyGzipped(path);
                 BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    JobEvent e = JobEvent.fromCsvLine(line);
                    if (e == null) {
                        continue;
                    }
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(e);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static InputStream openPossiblyGzipped(String path) throws Exception {
        InputStream in = new java.io.FileInputStream(path);
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    /**
     * Per-job stage detection (sessionization) based on Task SUBMIT inactivity gaps.
     *
     * A stage ends when there is no SUBMIT for {@code inactivityGapMicros}.
     * When the job has a terminal job event, we emit the maximum stage size.
     */
    public static class LongestStagePerJobProcessFunction
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long inactivityGapMicros;

        private transient ValueState<Long> lastSubmitTimestamp;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;

        private transient ValueState<Long> finishTimestamp;
        private transient ValueState<Long> finishEmitTimerTs;

        public LongestStagePerJobProcessFunction(long inactivityGapMicros) {
            this.inactivityGapMicros = inactivityGapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTimestamp = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("lastSubmitTimestamp", Long.class));
            currentStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("maxStageCount", Integer.class));

            finishTimestamp = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("finishTimestamp", Long.class));
            finishEmitTimerTs = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("finishEmitTimerTs", Long.class));
        }

        @Override
        public void processElement1(TaskEvent e, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (e == null) {
                return;
            }

            long eventTs = e.timestamp;
            Long finishedAt = finishTimestamp.value();
            if (finishedAt != null && eventTs > finishedAt) {
                return;
            }

            Long lastTs = lastSubmitTimestamp.value();
            Integer current = currentStageCount.value();
            if (current == null) {
                current = 0;
            }

            if (lastTs == null || eventTs - lastTs >= inactivityGapMicros) {
                Integer max = maxStageCount.value();
                if (max == null) {
                    max = 0;
                }
                if (current > max) {
                    maxStageCount.update(current);
                }
                current = 0;
            }

            currentStageCount.update(current + 1);
            lastSubmitTimestamp.update(eventTs);
        }

        @Override
        public void processElement2(JobEvent e, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (e == null || !e.isTerminalEvent()) {
                return;
            }

            long finishTs = e.timestamp;
            Long previousFinish = finishTimestamp.value();
            if (previousFinish != null) {
                return;
            }

            finishTimestamp.update(finishTs);

            // Ensure the final stage (even without a 10-minute inactivity gap) is included.
            long emitAt = finishTs + 1L;
            finishEmitTimerTs.update(emitAt);
            ctx.timerService().registerEventTimeTimer(emitAt);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long emitTs = finishEmitTimerTs.value();
            if (emitTs == null || timestamp != emitTs) {
                return;
            }

            Integer max = maxStageCount.value();
            if (max == null) {
                max = 0;
            }

            Integer current = currentStageCount.value();
            if (current != null && current > max) {
                max = current;
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            lastSubmitTimestamp.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTimestamp.clear();
            finishEmitTimerTs.clear();
        }
    }

    /**
     * Local sink used by the benchmark to produce a single output file.
     */
    public static class LocalTextFileSink extends RichSinkFunction<String> {
        private final String outputPath;
        private transient BufferedWriter writer;

        public LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output is required");
            }
            File f = new File(outputPath);
            File parent = f.getParentFile();
            if (parent != null) {
                parent.mkdirs();
            }
            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(f, false), StandardCharsets.UTF_8));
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
