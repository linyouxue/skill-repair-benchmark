package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final int JOB_EVENT_FAIL = 3;
    private static final int JOB_EVENT_FINISH = 4;
    private static final int JOB_EVENT_KILL = 5;
    private static final int JOB_EVENT_LOST = 6;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);

        // Gap (in seconds) between SUBMIT events that ends a stage.
        final int sesssize = params.getInt("sesssize", 600);
        final long inactivityGapMicros = sesssize * 1_000_000L;

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        SourceFunction<TaskEvent> taskSource = AppBase.taskSourceOrTest(new TaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = AppBase.jobSourceOrTest(new JobEventSource(jobInput));

        DataStream<TaskEvent> tasks = env
                .addSource(taskSource)
                .name("task-events-source")
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.timestampMicros));

        DataStream<JobEvent> jobs = env
                .addSource(jobSource)
                .name("job-events-source")
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.timestampMicros));

        DataStream<JobStageEvent> submitEvents = tasks
                .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT)
                .map((MapFunction<TaskEvent, JobStageEvent>) e -> JobStageEvent.taskSubmit(e.jobId));

        DataStream<JobStageEvent> jobEndEvents = jobs
                .filter(e -> e.eventType == JOB_EVENT_FAIL
                        || e.eventType == JOB_EVENT_FINISH
                        || e.eventType == JOB_EVENT_KILL
                        || e.eventType == JOB_EVENT_LOST)
                .map((MapFunction<JobEvent, JobStageEvent>) e -> JobStageEvent.jobEnd(e.jobId));

        DataStream<Tuple2<Long, Long>> longestStagePerJob = submitEvents
                .union(jobEndEvents)
                .keyBy(e -> e.jobId)
                .process(new LongestStageProcess(inactivityGapMicros));

        DataStream<String> outputLines = longestStagePerJob
                .map((MapFunction<Tuple2<Long, Long>, String>) v -> "(" + v.f0 + "," + v.f1 + ")");

        @SuppressWarnings("unchecked")
        org.apache.flink.streaming.api.functions.sink.SinkFunction<String> sink =
                (org.apache.flink.streaming.api.functions.sink.SinkFunction<String>)
                        AppBase.sinkOrTest(new LocalFileSink(outputPath));

        outputLines.addSink(sink).name("output-sink").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /** Union type for the keyed stage detection. */
    public static class JobStageEvent {
        public static final int KIND_TASK_SUBMIT = 0;
        public static final int KIND_JOB_END = 1;

        public long jobId;
        public int kind;

        public JobStageEvent() {}

        private JobStageEvent(long jobId, int kind) {
            this.jobId = jobId;
            this.kind = kind;
        }

        public static JobStageEvent taskSubmit(long jobId) {
            return new JobStageEvent(jobId, KIND_TASK_SUBMIT);
        }

        public static JobStageEvent jobEnd(long jobId) {
            return new JobStageEvent(jobId, KIND_JOB_END);
        }

        public boolean isSubmit() {
            return kind == KIND_TASK_SUBMIT;
        }

        public boolean isJobEnd() {
            return kind == KIND_JOB_END;
        }
    }

    /**
     * Detects per-job stages (event-time sessions) based on SUBMIT events separated by inactivityGap.
     *
     * <p>The pipeline reads bounded input files. To avoid emitting results before all task SUBMIT
     * events have been seen, results are emitted at end-of-input (MAX_WATERMARK). Jobs are included
     * only if they have a terminal job event in the job-events input.
     */
    public static class LongestStageProcess extends KeyedProcessFunction<Long, JobStageEvent, Tuple2<Long, Long>> {

        private static final long FINAL_TIMER = Long.MAX_VALUE;

        private final long inactivityGapMicros;

        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> stageEndTimer;
        private transient ValueState<Boolean> jobEnded;

        public LongestStageProcess(long inactivityGapMicros) {
            this.inactivityGapMicros = inactivityGapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            stageEndTimer = getRuntimeContext().getState(new ValueStateDescriptor<>("stageEndTimer", Long.class));
            jobEnded = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEnded", Boolean.class));
        }

        @Override
        public void processElement(JobStageEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (value.isSubmit()) {
                long eventTs = ctx.timestamp() == null ? 0L : ctx.timestamp();

                Long oldTimer = stageEndTimer.value();
                if (oldTimer != null && eventTs >= oldTimer) {
                    finalizeCurrentStageIfAny();
                    currentStageCount.clear();
                    stageEndTimer.clear();
                    oldTimer = null;
                }

                Long cnt = currentStageCount.value();
                if (cnt == null) {
                    cnt = 0L;
                }
                currentStageCount.update(cnt + 1L);

                long timerTs = eventTs + inactivityGapMicros;

                if (oldTimer != null) {
                    ctx.timerService().deleteEventTimeTimer(oldTimer);
                }
                ctx.timerService().registerEventTimeTimer(timerTs);
                stageEndTimer.update(timerTs);
                return;
            }

            if (value.isJobEnd()) {
                jobEnded.update(true);
                ctx.timerService().registerEventTimeTimer(FINAL_TIMER);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long endTimer = stageEndTimer.value();
            if (endTimer != null && timestamp == endTimer) {
                finalizeCurrentStageIfAny();
                stageEndTimer.clear();
                currentStageCount.clear();
                return;
            }

            if (timestamp == FINAL_TIMER) {
                Boolean ended = jobEnded.value();
                if (ended == null || !ended) {
                    return;
                }

                finalizeCurrentStageIfAny();

                Long max = maxStageCount.value();
                if (max == null) {
                    max = 0L;
                }
                out.collect(Tuple2.of(ctx.getCurrentKey(), max));

                currentStageCount.clear();
                maxStageCount.clear();
                stageEndTimer.clear();
                jobEnded.clear();
            }
        }

        private void finalizeCurrentStageIfAny() throws Exception {
            Long cnt = currentStageCount.value();
            if (cnt == null || cnt == 0L) {
                return;
            }
            Long max = maxStageCount.value();
            if (max == null || cnt > max) {
                maxStageCount.update(cnt);
            }
        }
    }

    /** Reads a single gzipped CSV file of task_events into TaskEvent objects. */
    public static class TaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        public TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input must be provided");
            }
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    String[] parts = line.split(",", -1);
                    if (parts.length < 6) {
                        continue;
                    }

                    long timestampMicros = parseLongOr(parts[0], -1L);
                    long jobId = parseLongOr(parts[2], -1L);
                    long taskIndex = parseLongOr(parts[3], -1L);
                    int eventType = (int) parseLongOr(parts[5], -1L);
                    if (timestampMicros < 0 || jobId < 0 || taskIndex < 0 || eventType < 0) {
                        continue;
                    }

                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(new TaskEvent(timestampMicros, jobId, taskIndex, eventType));
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Reads a single gzipped CSV file of job_events into JobEvent objects. */
    public static class JobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        public JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input must be provided");
            }
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    String[] parts = line.split(",", -1);
                    if (parts.length < 4) {
                        continue;
                    }

                    long timestampMicros = parseLongOr(parts[0], -1L);
                    long jobId = parseLongOr(parts[2], -1L);
                    int eventType = (int) parseLongOr(parts[3], -1L);
                    if (timestampMicros < 0 || jobId < 0 || eventType < 0) {
                        continue;
                    }

                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(new JobEvent(timestampMicros, jobId, eventType));
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Writes one record per line to a single local file. */
    public static class LocalFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        public LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output must be provided");
            }
            Path p = Path.of(outputPath);
            if (p.getParent() != null) {
                Files.createDirectories(p.getParent());
            }
            writer = Files.newBufferedWriter(
                    p,
                    StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.TRUNCATE_EXISTING);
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

    private static long parseLongOr(String v, long defaultValue) {
        if (v == null || v.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(v);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }
}
