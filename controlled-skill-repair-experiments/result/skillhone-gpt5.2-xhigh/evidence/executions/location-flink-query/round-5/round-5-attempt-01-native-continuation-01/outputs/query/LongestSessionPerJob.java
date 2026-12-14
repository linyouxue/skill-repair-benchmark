package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.io.Serializable;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.util.Objects;
import java.util.zip.GZIPInputStream;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;
import org.apache.flink.api.java.utils.ParameterTool;

public class LongestSessionPerJob extends AppBase {

    private static final byte KIND_TASK_SUBMIT = 0;
    private static final byte KIND_JOB_TERMINAL = 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: task_input, job_input, output");
        }

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);
        env.getConfig().setAutoWatermarkInterval(1000L);

        DataStream<TaskEvent> taskEventsStream =
                env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                        .name("task-events")
                        .setParallelism(1);

        DataStream<JobEvent> jobEventsStream =
                env.addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                        .name("job-events")
                        .setParallelism(1);

        WatermarkStrategy<TaskEvent> taskWm =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestampMillis());

        WatermarkStrategy<JobEvent> jobWm =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestampMillis());

        DataStream<JobTaskEvent> taskSubmits =
                taskEventsStream
                        .assignTimestampsAndWatermarks(taskWm)
                        .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT)
                        .map((MapFunction<TaskEvent, JobTaskEvent>)
                                e -> new JobTaskEvent(e.jobId, e.timestampMillis(), KIND_TASK_SUBMIT))
                        .name("task-submits");

        DataStream<JobTaskEvent> jobTerminals =
                jobEventsStream
                        .assignTimestampsAndWatermarks(jobWm)
                        .filter(JobEvent::isTerminal)
                        .map((MapFunction<JobEvent, JobTaskEvent>)
                                e -> new JobTaskEvent(e.jobId, e.timestampMillis(), KIND_JOB_TERMINAL))
                        .name("job-terminals");

        long sessionGapMs = sesssize * 1000L;
        long allowedLatenessMs = 0L;

        DataStream<String> result =
                taskSubmits
                        .union(jobTerminals)
                        .keyBy(e -> e.jobId)
                        .process(new LongestStagePerJobProcess(sessionGapMs, allowedLatenessMs))
                        .name("longest-stage-per-job");

        result.addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>)
                        sinkOrTest(new LocalFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    public static class JobTaskEvent implements Serializable {
        public long jobId;
        public long timestampMs;
        public byte kind;

        public JobTaskEvent() {}

        public JobTaskEvent(long jobId, long timestampMs, byte kind) {
            this.jobId = jobId;
            this.timestampMs = timestampMs;
            this.kind = kind;
        }
    }

    public static class LongestStagePerJobProcess
            extends KeyedProcessFunction<Long, JobTaskEvent, String> {

        private final long sessionGapMs;
        private final long allowedLatenessMs;

        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> terminalTs;
        private transient ValueState<Long> emitTimerTs;

        public LongestStagePerJobProcess(long sessionGapMs, long allowedLatenessMs) {
            this.sessionGapMs = sessionGapMs;
            this.allowedLatenessMs = allowedLatenessMs;
        }

        @Override
        public void open(Configuration parameters) {
            currentStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            lastSubmitTs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            terminalTs = getRuntimeContext().getState(new ValueStateDescriptor<>("terminalTs", Long.class));
            emitTimerTs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("emitTimerTs", Long.class));
        }

        @Override
        public void processElement(JobTaskEvent event, Context ctx, Collector<String> out) throws Exception {
            if (event.kind == KIND_TASK_SUBMIT) {
                handleSubmit(event);
            } else if (event.kind == KIND_JOB_TERMINAL) {
                handleTerminal(event, ctx);
            }
        }

        private void handleSubmit(JobTaskEvent event) throws Exception {
            Long terminal = terminalTs.value();
            if (terminal != null && event.timestampMs > terminal) {
                return;
            }

            Long last = lastSubmitTs.value();
            long current = getOrZero(currentStageCount.value());
            long max = getOrZero(maxStageCount.value());

            if (last != null && event.timestampMs - last >= sessionGapMs) {
                if (current > max) {
                    max = current;
                }
                current = 0L;
            }

            current += 1L;
            lastSubmitTs.update(event.timestampMs);
            currentStageCount.update(current);
            maxStageCount.update(max);
        }

        private void handleTerminal(JobTaskEvent event, Context ctx) throws Exception {
            if (terminalTs.value() != null) {
                return;
            }

            long current = getOrZero(currentStageCount.value());
            long max = getOrZero(maxStageCount.value());
            if (current > max) {
                max = current;
            }
            maxStageCount.update(max);

            terminalTs.update(event.timestampMs);
            long timerTs = event.timestampMs + allowedLatenessMs;
            emitTimerTs.update(timerTs);
            ctx.timerService().registerEventTimeTimer(timerTs);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long emitTs = emitTimerTs.value();
            if (emitTs == null || !Objects.equals(emitTs, timestamp)) {
                return;
            }

            long current = getOrZero(currentStageCount.value());
            long max = getOrZero(maxStageCount.value());
            if (current > max) {
                max = current;
            }

            out.collect("(" + ctx.getCurrentKey() + "," + max + ")");

            currentStageCount.clear();
            maxStageCount.clear();
            lastSubmitTs.clear();
            terminalTs.clear();
            emitTimerTs.clear();
        }

        private static long getOrZero(Long v) {
            return v == null ? 0L : v;
        }
    }

    public static class TaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader br =
                    new BufferedReader(
                            new InputStreamReader(
                                    new GZIPInputStream(new FileInputStream(path)),
                                    StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent ev = TaskEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(ev);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    public static class JobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader br =
                    new BufferedReader(
                            new InputStreamReader(
                                    new GZIPInputStream(new FileInputStream(path)),
                                    StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent ev = JobEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(ev);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    public static class LocalFileSink extends RichSinkFunction<String> {
        private final String path;
        private transient BufferedWriter writer;

        public LocalFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path p = Path.of(path);
            if (p.getParent() != null) {
                Files.createDirectories(p.getParent());
            }
            writer =
                    Files.newBufferedWriter(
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
                writer.close();
            }
        }
    }
}
