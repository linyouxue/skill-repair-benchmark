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
import org.apache.flink.core.fs.FSDataInputStream;
import org.apache.flink.core.fs.FileSystem;
import org.apache.flink.core.fs.Path;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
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
        final int sesssize = params.getInt("sesssize", 600);

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        final long sessionGapMs = sesssize * 1_000L;

        SourceFunction<TaskEvent> defaultTaskSource = taskInput == null ? new NoopTaskSource() : new TaskEventSource(taskInput);
        SourceFunction<JobEvent> defaultJobSource = jobInput == null ? new NoopJobSource() : new JobEventSource(jobInput);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(defaultTaskSource);
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(defaultJobSource);

        if (taskInput == null && taskSource instanceof NoopTaskSource) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (jobInput == null && jobSource instanceof NoopJobSource) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }

        DataStream<TaskEvent> tasks = env.addSource(taskSource).name("task-events");
        DataStream<JobEvent> jobs = env.addSource(jobSource).name("job-events");

        WatermarkStrategy<TaskEvent> taskWm = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.getTimestampMillis());

        WatermarkStrategy<JobEvent> jobWm = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.getTimestampMillis());

        SingleOutputStreamOperator<TaskEvent> submitTasks = tasks
                .assignTimestampsAndWatermarks(taskWm)
                .filter(TaskEvent::isSubmit)
                .name("task-submit-events");

        SingleOutputStreamOperator<JobEvent> terminalJobs = jobs
                .assignTimestampsAndWatermarks(jobWm)
                .filter(JobEvent::isTerminal)
                .name("terminal-job-events");

        SingleOutputStreamOperator<Tuple2<Long, Long>> result = submitTasks
                .keyBy(TaskEvent::getJobId)
                .connect(terminalJobs.keyBy(JobEvent::getJobId))
                .process(new LongestStageOnJobFinish(sessionGapMs))
                .name("longest-stage-per-job");

        SinkFunction<Tuple2<Long, Long>> defaultSink = outputPath == null ? new NoopSink<>() : new Tuple2TextFileSink(outputPath);
        @SuppressWarnings("unchecked")
        SinkFunction<Tuple2<Long, Long>> sink = (SinkFunction<Tuple2<Long, Long>>) sinkOrTest(defaultSink);

        if (outputPath == null && sink instanceof NoopSink) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        result.addSink(sink).name("output").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStageOnJobFinish extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long sessionGapMs;

        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> lastSubmitTimestamp;
        private transient ValueState<Long> finishTimestamp;
        private transient ValueState<Boolean> emitted;

        private LongestStageOnJobFinish(long sessionGapMs) {
            this.sessionGapMs = sessionGapMs;
        }

        @Override
        public void open(Configuration parameters) {
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            lastSubmitTimestamp = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTimestamp", Long.class));
            finishTimestamp = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTimestamp", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long ts = ctx.timestamp() == null ? value.getTimestampMillis() : ctx.timestamp();

            Long finishTs = finishTimestamp.value();
            if (finishTs != null && ts > finishTs) {
                return;
            }

            Long lastTs = lastSubmitTimestamp.value();
            long currCount = nonNull(currentStageCount.value());
            long maxCount = nonNull(maxStageCount.value());

            if (lastTs != null && ts - lastTs > sessionGapMs) {
                maxCount = Math.max(maxCount, currCount);
                currCount = 0L;
            }

            currCount += 1L;

            currentStageCount.update(currCount);
            maxStageCount.update(maxCount);
            lastSubmitTimestamp.update(ts);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long ts = ctx.timestamp() == null ? value.getTimestampMillis() : ctx.timestamp();

            Long existingFinish = finishTimestamp.value();
            if (existingFinish == null || ts < existingFinish) {
                finishTimestamp.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long finishTs = finishTimestamp.value();
            if (finishTs == null || timestamp != finishTs) {
                return;
            }

            long currCount = nonNull(currentStageCount.value());
            long maxCount = nonNull(maxStageCount.value());
            long finalMax = Math.max(maxCount, currCount);

            out.collect(Tuple2.of(ctx.getCurrentKey(), finalMax));

            emitted.update(true);
            currentStageCount.clear();
            maxStageCount.clear();
            lastSubmitTimestamp.clear();
            finishTimestamp.clear();
        }

        private static long nonNull(Long v) {
            return v == null ? 0L : v;
        }
    }

    private static final class TaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            Path p = new Path(path);
            FileSystem fs = p.getFileSystem();

            try (FSDataInputStream input = fs.open(p);
                 InputStream maybeDecompressed = path.endsWith(".gz") ? new GZIPInputStream(input) : input;
                 BufferedReader br = new BufferedReader(new InputStreamReader(maybeDecompressed, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent e = TaskEvent.fromCsvLine(line);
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

    private static final class JobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            Path p = new Path(path);
            FileSystem fs = p.getFileSystem();

            try (FSDataInputStream input = fs.open(p);
                 InputStream maybeDecompressed = path.endsWith(".gz") ? new GZIPInputStream(input) : input;
                 BufferedReader br = new BufferedReader(new InputStreamReader(maybeDecompressed, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent e = JobEvent.fromCsvLine(line);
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

    private static final class Tuple2TextFileSink extends RichSinkFunction<Tuple2<Long, Long>> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private Tuple2TextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            super.open(parameters);
            File file = new File(outputPath);
            File parent = file.getParentFile();
            if (parent != null && !parent.exists()) {
                //noinspection ResultOfMethodCallIgnored
                parent.mkdirs();
            }
            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(file, false), StandardCharsets.UTF_8));
        }

        @Override
        public void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            writer.write(value.toString());
            writer.newLine();
        }

        @Override
        public void close() throws Exception {
            if (writer != null) {
                writer.flush();
                writer.close();
            }
            super.close();
        }
    }

    private static final class NoopTaskSource implements SourceFunction<TaskEvent> {
        @Override
        public void run(SourceContext<TaskEvent> ctx) {
        }

        @Override
        public void cancel() {
        }
    }

    private static final class NoopJobSource implements SourceFunction<JobEvent> {
        @Override
        public void run(SourceContext<JobEvent> ctx) {
        }

        @Override
        public void cancel() {
        }
    }

    private static final class NoopSink<T> implements SinkFunction<T> {
    }
}
