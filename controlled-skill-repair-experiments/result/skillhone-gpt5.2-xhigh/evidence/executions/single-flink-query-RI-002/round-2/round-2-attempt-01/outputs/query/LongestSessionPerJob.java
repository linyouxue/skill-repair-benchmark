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

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Objects;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long MICROS_PER_SECOND = 1_000_000L;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);

        // inactivity gap in seconds; default is 10 minutes
        final int sesssize = params.getInt("sesssize", 600);
        final long gapUs = sesssize * MICROS_PER_SECOND;

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        SourceFunction<TaskEvent> taskSource = (AppBase.taskEvents != null)
                ? AppBase.taskEvents
                : new TaskEventSource(taskInput);

        SourceFunction<JobEvent> jobSource = (AppBase.jobEvents != null)
                ? AppBase.jobEvents
                : new JobEventSource(jobInput);

        DataStream<TaskEvent> tasks = env.addSource(taskSource)
                .name("task-events");

        DataStream<JobEvent> jobs = env.addSource(jobSource)
                .name("job-events");

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, recordTimestamp) -> e.timestamp)
                .withIdleness(Duration.ofSeconds(30));

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, recordTimestamp) -> e.timestamp)
                .withIdleness(Duration.ofSeconds(30));

        DataStream<TaskEvent> submitTasks = tasks
                .filter(TaskEvent::isSubmit)
                .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> finishedJobs = jobs
                .filter(JobEvent::isFinish)
                .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<Tuple2<Long, Long>> longestStagePerFinishedJob = submitTasks
                .keyBy(e -> e.jobId)
                .connect(finishedJobs.keyBy(e -> e.jobId))
                .process(new LongestStageOnJobFinish(gapUs))
                .name("longest-stage-on-job-finish");

        DataStream<String> formatted = longestStagePerFinishedJob
                .map(t -> "(" + t.f0 + "," + t.f1 + ")")
                .name("format-output");

        SinkFunction<String> sink = (AppBase.out != null)
                ? (SinkFunction<String>) AppBase.out
                : new LocalFileSink(outputPath);

        formatted
                .addSink(sink)
                .setParallelism(1)
                .name("local-file-sink");

        env.execute("LongestSessionPerJob");
    }

    private static BufferedReader openMaybeGzip(String path) throws Exception {
        InputStream raw = new FileInputStream(path);
        InputStream in = path.endsWith(".gz") ? new GZIPInputStream(raw) : raw;
        return new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
    }

    public static final class TaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public TaskEventSource(String path) {
            this.path = Objects.requireNonNull(path, "task_input must be set");
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader br = openMaybeGzip(path)) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (!line.isEmpty()) {
                        ctx.collect(TaskEvent.fromCsvLine(line));
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    public static final class JobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public JobEventSource(String path) {
            this.path = Objects.requireNonNull(path, "job_input must be set");
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader br = openMaybeGzip(path)) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (!line.isEmpty()) {
                        ctx.collect(JobEvent.fromCsvLine(line));
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Single-parallelism sink that writes one record per line to a local file. */
    public static final class LocalFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        public LocalFileSink(String path) {
            this.path = Objects.requireNonNull(path, "output path must be set");
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File file = new File(path);
            File parent = file.getParentFile();
            if (parent != null) {
                parent.mkdirs();
            }
            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(file, false), StandardCharsets.UTF_8));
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

    /**
     * Computes stage sizes (sessionized by SUBMIT inactivity) per job, and emits the maximum stage size
     * once a job FINISH event has been observed and the watermark passes that finish timestamp.
     */
    public static final class LongestStageOnJobFinish
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long gapMs;

        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> jobFinishTs;

        public LongestStageOnJobFinish(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            jobFinishTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobFinishTs", Long.class));
        }

        @Override
        public void processElement1(TaskEvent task, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (!task.isSubmit()) {
                return;
            }

            long ts = task.timestamp / MICROS_TO_MILLIS;

            Long last = lastSubmitTs.value();
            long cur = valueOrZero(currentStageCount.value());
            long max = valueOrZero(maxStageCount.value());

            if (last != null && (ts - last) > gapMs) {
                max = Math.max(max, cur);
                cur = 0L;
            }

            cur += 1L;
            currentStageCount.update(cur);
            maxStageCount.update(max);
            lastSubmitTs.update(ts);

        }

        @Override
        public void processElement2(JobEvent job, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (!job.isFinish()) {
                return;
            }

            long finishTs = job.timestamp / MICROS_TO_MILLIS;
            Long existing = jobFinishTs.value();
            if (existing == null || finishTs < existing) {
                jobFinishTs.update(finishTs);
                ctx.timerService().registerEventTimeTimer(finishTs);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long finishTs = jobFinishTs.value();
            if (finishTs != null && timestamp == finishTs) {
                long cur = valueOrZero(currentStageCount.value());
                long max = valueOrZero(maxStageCount.value());
                long finalMax = Math.max(max, cur);
                out.collect(Tuple2.of(ctx.getCurrentKey(), finalMax));
                clearAllState();
                return;
            }

        }

        private static long valueOrZero(Long v) {
            return v == null ? 0L : v;
        }

        private void clearAllState() throws Exception {
            currentStageCount.clear();
            maxStageCount.clear();
            lastSubmitTs.clear();
            jobFinishTs.clear();
        }
    }
}
