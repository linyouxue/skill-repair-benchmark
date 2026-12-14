package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Serializable;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.util.Collector;

public class LongestSessionPerJob extends AppBase {


    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException(
                    "Required parameters: --task_input <path> --job_input <path> --output <path>");
        }

        long sessionGapMs = sesssize * 1_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);
        // Emit watermarks frequently so event-time timers fire in quick local runs.
        env.getConfig().setAutoWatermarkInterval(1L);

        WatermarkStrategy<TaskEvent> taskWatermarks =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((event, ts) -> event.getTimestampMillis());

        WatermarkStrategy<JobEvent> jobWatermarks =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((event, ts) -> event.getTimestampMillis());

        DataStream<TaskEvent> taskEventsStream =
                env.addSource(taskSourceOrTest(new CsvGzipTaskEventSource(taskInput)))
                        .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> jobEventsStream =
                env.addSource(jobSourceOrTest(new CsvGzipJobEventSource(jobInput)))
                        .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<JobActivity> submitEvents =
                taskEventsStream
                        .filter(TaskEvent::isSubmit)
                        .map((TaskEvent e) -> JobActivity.submit(e.jobId, e.getTimestampMillis()))
                        .returns(JobActivity.class);

        DataStream<JobActivity> terminalJobEvents =
                jobEventsStream
                        .filter(JobEvent::isTerminal)
                        .map((JobEvent e) -> JobActivity.finish(e.jobId, e.getTimestampMillis()))
                        .returns(JobActivity.class);

        DataStream<Tuple2<Long, Long>> result =
                submitEvents
                        .union(terminalJobEvents)
                        .keyBy(e -> e.jobId)
                        .process(new LongestStageOnJobFinish(sessionGapMs));

        result.addSink((SinkFunction<Tuple2<Long, Long>>) sinkOrTest(new LocalFileSink<>(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /** Union stream element representing either a task SUBMIT or a terminal job event. */
    public static class JobActivity implements Serializable {
        public static final byte KIND_SUBMIT = 0;
        public static final byte KIND_JOB_FINISH = 1;

        public long jobId;
        public long timestampMs;
        public byte kind;

        public JobActivity() {}

        private JobActivity(long jobId, long timestampMs, byte kind) {
            this.jobId = jobId;
            this.timestampMs = timestampMs;
            this.kind = kind;
        }

        public static JobActivity submit(long jobId, long timestampMs) {
            return new JobActivity(jobId, timestampMs, KIND_SUBMIT);
        }

        public static JobActivity finish(long jobId, long timestampMs) {
            return new JobActivity(jobId, timestampMs, KIND_JOB_FINISH);
        }

        public boolean isSubmit() {
            return kind == KIND_SUBMIT;
        }

        public boolean isJobFinish() {
            return kind == KIND_JOB_FINISH;
        }
    }

    /**
     * For each job, identify stages (task SUBMIT sessions separated by 10 minutes of inactivity) and
     * emit the maximum stage size once the job reaches a terminal state.
     */
    public static class LongestStageOnJobFinish
            extends KeyedProcessFunction<Long, JobActivity, Tuple2<Long, Long>> {

        private final long sessionGapMs;

        private transient ValueState<Long> lastSubmitTsMs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> jobFinishTsMs;
        private transient ValueState<Boolean> emitted;

        public LongestStageOnJobFinish(long sessionGapMs) {
            this.sessionGapMs = sessionGapMs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("lastSubmitTsMs", Long.class));
            currentStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            jobFinishTsMs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("jobFinishTsMs", Long.class));
            emitted =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement(JobActivity value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            if (value.isSubmit()) {
                handleSubmit(value);
                return;
            }

            if (value.isJobFinish()) {
                handleJobFinish(value, ctx);
            }
        }

        private void handleSubmit(JobActivity value) throws Exception {
            Long finishTs = jobFinishTsMs.value();
            if (finishTs != null && value.timestampMs > finishTs) {
                return;
            }

            Long lastTs = lastSubmitTsMs.value();
            Long currCount = currentStageCount.value();
            Long maxCount = maxStageCount.value();

            if (currCount == null) {
                currCount = 0L;
            }
            if (maxCount == null) {
                maxCount = 0L;
            }

            if (lastTs != null && value.timestampMs - lastTs >= sessionGapMs) {
                maxCount = Math.max(maxCount, currCount);
                currCount = 1L;
            } else {
                currCount = currCount + 1L;
            }

            lastSubmitTsMs.update(value.timestampMs);
            currentStageCount.update(currCount);
            maxStageCount.update(maxCount);
        }

        private void handleJobFinish(JobActivity value, Context ctx) throws Exception {
            Long existing = jobFinishTsMs.value();
            if (existing != null && value.timestampMs >= existing) {
                return;
            }

            if (existing != null) {
                ctx.timerService().deleteEventTimeTimer(existing + 1L);
            }

            jobFinishTsMs.update(value.timestampMs);
            ctx.timerService().registerEventTimeTimer(value.timestampMs + 1L);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long finishTs = jobFinishTsMs.value();
            if (finishTs == null || timestamp != finishTs + 1L) {
                return;
            }

            Long currCount = currentStageCount.value();
            Long maxCount = maxStageCount.value();
            if (currCount == null) {
                currCount = 0L;
            }
            if (maxCount == null) {
                maxCount = 0L;
            }

            maxCount = Math.max(maxCount, currCount);
            out.collect(Tuple2.of(ctx.getCurrentKey(), maxCount));

            clearState(ctx);
        }

        private void clearState(OnTimerContext ctx) throws Exception {
            Long finishTs = jobFinishTsMs.value();
            if (finishTs != null) {
                ctx.timerService().deleteEventTimeTimer(finishTs + 1L);
            }

            emitted.update(true);
            lastSubmitTsMs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobFinishTsMs.clear();
        }
    }

    /** Source that reads gzipped CSV task-event files. */
    public static class CsvGzipTaskEventSource extends RichSourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public CsvGzipTaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream raw = new FileInputStream(path);
                    InputStream in =
                            path.endsWith(".gz") ? new GZIPInputStream(raw) : raw;
                    BufferedReader reader =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    ctx.collect(TaskEvent.fromCsv(line));
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Source that reads gzipped CSV job-event files. */
    public static class CsvGzipJobEventSource extends RichSourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public CsvGzipJobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream raw = new FileInputStream(path);
                    InputStream in =
                            path.endsWith(".gz") ? new GZIPInputStream(raw) : raw;
                    BufferedReader reader =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    ctx.collect(JobEvent.fromCsv(line));
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Simple single-parallelism sink writing one line per element. */
    public static class LocalFileSink<T> extends RichSinkFunction<T> {

        private final String outputPath;
        private transient OutputStreamWriter writer;

        public LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path path = Path.of(outputPath);
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer =
                    new OutputStreamWriter(
                            Files.newOutputStream(
                                    path,
                                    StandardOpenOption.CREATE,
                                    StandardOpenOption.TRUNCATE_EXISTING,
                                    StandardOpenOption.WRITE),
                            StandardCharsets.UTF_8);
        }

        @Override
        public void invoke(T value, Context context) throws Exception {
            writer.write(String.valueOf(value));
            writer.write('\n');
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
