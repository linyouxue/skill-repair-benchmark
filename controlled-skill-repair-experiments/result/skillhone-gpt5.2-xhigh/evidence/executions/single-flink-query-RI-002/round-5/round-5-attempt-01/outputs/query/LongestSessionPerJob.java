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
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final byte KIND_TASK_SUBMIT = 0;
    private static final byte KIND_JOB_FINISH = 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);

        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);

        final int sesssize = params.getInt("sesssize", 600);
        final long inactivityGapMs = sesssize * 1_000L;

        if (AppBase.taskEvents == null && taskInput == null) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (AppBase.jobEvents == null && jobInput == null) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }
        if (AppBase.out == null && outputPath == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        WatermarkStrategy<TaskEvent> taskWatermarks =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((event, recordTimestamp) -> event.timestampMillis());

        WatermarkStrategy<JobEvent> jobWatermarks =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((event, recordTimestamp) -> event.timestampMillis());

        DataStream<TaskEvent> taskStream =
                env.addSource(taskSourceOrTest(new TaskEventCsvSource(taskInput)))
                        .name("task-events")
                        .setParallelism(1)
                        .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> jobStream =
                env.addSource(jobSourceOrTest(new JobEventCsvSource(jobInput)))
                        .name("job-events")
                        .setParallelism(1)
                        .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<StageEvent> submitEvents =
                taskStream
                        .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT)
                        .map(e -> new StageEvent(e.jobId, KIND_TASK_SUBMIT));

        DataStream<StageEvent> finishEvents =
                jobStream
                        .filter(e -> e.eventType == JobEvent.EVENT_FINISH)
                        .map(e -> new StageEvent(e.jobId, KIND_JOB_FINISH));

        DataStream<String> output =
                submitEvents
                        .union(finishEvents)
                        .keyBy(e -> e.jobId)
                        .process(new LongestStageOnJobFinish(inactivityGapMs))
                        .map(t -> "(" + t.f0 + "," + t.f1 + ")");

        output.addSink((SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    public static class StageEvent {
        public long jobId;
        public byte kind;

        public StageEvent() {}

        public StageEvent(long jobId, byte kind) {
            this.jobId = jobId;
            this.kind = kind;
        }
    }

    /** Reads a single (possibly gzipped) CSV file of task events. */
    public static class TaskEventCsvSource extends RichSourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public TaskEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is null");
            }

            Path p = Paths.get(path);
            try (InputStream rawIn = Files.newInputStream(p);
                    InputStream in = path.endsWith(".gz") ? new GZIPInputStream(rawIn) : rawIn;
                    BufferedReader br =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsv(line);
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

    /** Reads a single (possibly gzipped) CSV file of job events. */
    public static class JobEventCsvSource extends RichSourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public JobEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is null");
            }

            Path p = Paths.get(path);
            try (InputStream rawIn = Files.newInputStream(p);
                    InputStream in = path.endsWith(".gz") ? new GZIPInputStream(rawIn) : rawIn;
                    BufferedReader br =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsv(line);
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

    /** Writes one record per line to a local filesystem path (single parallelism). */
    public static class LocalTextFileSink extends RichSinkFunction<String> {
        private final String path;
        private transient BufferedWriter writer;

        public LocalTextFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("output is null");
            }
            Path p = Paths.get(path);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer =
                    new BufferedWriter(
                            new OutputStreamWriter(Files.newOutputStream(p), StandardCharsets.UTF_8));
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
     * For each job, form stages from task SUBMIT events separated by an inactivity gap.
     * Emit (jobId, longestStageTaskCount) once the job FINISH event is complete in event time.
     */
    public static class LongestStageOnJobFinish
            extends KeyedProcessFunction<Long, StageEvent, Tuple2<Long, Integer>> {

        private final long inactivityGapMs;

        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> stageCloseTimerTs;
        private transient ValueState<Long> jobFinishTs;
        private transient ValueState<Boolean> emitted;

        public LongestStageOnJobFinish(long inactivityGapMs) {
            this.inactivityGapMs = inactivityGapMs;
        }

        @Override
        public void open(Configuration parameters) {
            currentStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            lastSubmitTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            stageCloseTimerTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("stageCloseTimerTs", Long.class));
            jobFinishTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("jobFinishTs", Long.class));
            emitted =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement(StageEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long ts = ctx.timestamp();
            if (ts == null) {
                return;
            }

            if (value.kind == KIND_TASK_SUBMIT) {
                Long finishTs = jobFinishTs.value();
                if (finishTs != null && ts > finishTs) {
                    return;
                }

                int cur = stateOrDefault(currentStageCount.value(), 0);
                int max = stateOrDefault(maxStageCount.value(), 0);

                Long last = lastSubmitTs.value();
                if (last != null && ts - last >= inactivityGapMs) {
                    max = Math.max(max, cur);
                    cur = 0;
                }

                cur += 1;

                currentStageCount.update(cur);
                maxStageCount.update(max);
                lastSubmitTs.update(ts);

                long closeTs = ts + inactivityGapMs;
                stageCloseTimerTs.update(closeTs);
                ctx.timerService().registerEventTimeTimer(closeTs);
            } else if (value.kind == KIND_JOB_FINISH) {
                Long finishTs = jobFinishTs.value();
                if (finishTs == null || ts < finishTs) {
                    jobFinishTs.update(ts);
                    ctx.timerService().registerEventTimeTimer(ts);
                }
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            int cur = stateOrDefault(currentStageCount.value(), 0);
            int max = stateOrDefault(maxStageCount.value(), 0);

            Long closeTs = stageCloseTimerTs.value();
            Long finishTs = jobFinishTs.value();

            if (closeTs != null
                    && timestamp == closeTs
                    && (finishTs == null || timestamp <= finishTs)) {
                max = Math.max(max, cur);
                maxStageCount.update(max);

                currentStageCount.update(0);
                lastSubmitTs.clear();
                stageCloseTimerTs.clear();
                cur = 0;
            }

            if (finishTs != null && timestamp == finishTs) {
                max = Math.max(max, cur);
                out.collect(Tuple2.of(ctx.getCurrentKey(), max));

                emitted.update(true);

                currentStageCount.clear();
                maxStageCount.clear();
                lastSubmitTs.clear();
                stageCloseTimerTs.clear();
                jobFinishTs.clear();
            }
        }

        private static int stateOrDefault(Integer v, int defaultVal) {
            return v == null ? defaultVal : v;
        }
    }
}
