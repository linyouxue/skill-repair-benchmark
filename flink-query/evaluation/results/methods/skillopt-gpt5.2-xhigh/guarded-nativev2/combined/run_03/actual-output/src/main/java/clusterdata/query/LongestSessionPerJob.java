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
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long END_OF_INPUT_TIMER_TS = Long.MAX_VALUE - 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> taskEventsStream = env.addSource(
                        taskSourceOrTest(new TaskEventFileSource(taskInput)))
                .name("task-events")
                .filter(e -> e != null)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.timestamp));

        DataStream<Tuple2<Long, Integer>> maxStageSizePerJob = taskEventsStream
                .filter(e -> e.eventType == TaskEvent.SUBMIT)
                .name("task-submit-only")
                .keyBy(TaskEvent::getJobId)
                .process(new LongestStageSizePerJob(sesssize))
                .name("longest-stage-size");

        DataStream<JobEvent> terminalJobEvents = env.addSource(
                        jobSourceOrTest(new JobEventFileSource(jobInput)))
                .name("job-events")
                .filter(e -> e != null)
                .filter(JobEvent::isTerminalEvent)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.timestamp));

        DataStream<Tuple2<Long, Integer>> result = maxStageSizePerJob
                .connect(terminalJobEvents)
                .keyBy(t -> t.f0, JobEvent::getJobId)
                .process(new EmitResultsForFinishedJobs())
                .name("emit-finished-job-results");

        SinkFunction<Tuple2<Long, Integer>> sink = new LocalTupleSink(outputPath);
        //noinspection unchecked
        result.addSink((SinkFunction<Tuple2<Long, Integer>>) sinkOrTest(sink))
                .name("result-sink")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /** Source that reads a single local (gzipped) CSV file of task events. */
    public static class TaskEventFileSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        public TaskEventFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input must be provided when no test source is injected");
            }

            InputStream is = new FileInputStream(path);
            if (path.endsWith(".gz")) {
                is = new GZIPInputStream(is);
            }

            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    TaskEvent ev = TaskEvent.fromString(line);
                    if (ev == null) {
                        continue;
                    }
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

    /** Source that reads a single local (gzipped) CSV file of job events. */
    public static class JobEventFileSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        public JobEventFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input must be provided when no test source is injected");
            }

            InputStream is = new FileInputStream(path);
            if (path.endsWith(".gz")) {
                is = new GZIPInputStream(is);
            }

            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    JobEvent ev = JobEvent.fromString(line);
                    if (ev == null) {
                        continue;
                    }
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

    /**
     * Computes the number of task SUBMIT events in the largest stage per job.
     *
     * <p>A stage is a maximal contiguous run of SUBMIT events where the gap between consecutive SUBMIT
     * events is strictly less than {@code sesssize} seconds.
     */
    public static class LongestStageSizePerJob
            extends KeyedProcessFunction<Long, TaskEvent, Tuple2<Long, Integer>> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Boolean> timerRegistered;

        public LongestStageSizePerJob(int sesssizeSeconds) {
            this.gapMicros = sesssizeSeconds * 1_000_000L;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            timerRegistered =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("timerRegistered", Boolean.class));
        }

        @Override
        public void processElement(TaskEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            if (value.eventType != TaskEvent.SUBMIT) {
                return;
            }

            Boolean registered = timerRegistered.value();
            if (registered == null || !registered) {
                ctx.timerService().registerEventTimeTimer(END_OF_INPUT_TIMER_TS);
                timerRegistered.update(true);
            }

            Long lastTs = lastSubmitTs.value();
            Integer cur = currentStageCount.value();
            Integer max = maxStageCount.value();
            if (cur == null) {
                cur = 0;
            }
            if (max == null) {
                max = 0;
            }

            if (lastTs == null) {
                lastSubmitTs.update(value.timestamp);
                currentStageCount.update(1);
                maxStageCount.update(max);
                return;
            }

            long delta = value.timestamp - lastTs;
            if (delta < gapMicros) {
                currentStageCount.update(cur + 1);
            } else {
                max = Math.max(max, cur);
                maxStageCount.update(max);
                currentStageCount.update(1);
            }

            lastSubmitTs.update(value.timestamp);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Integer cur = currentStageCount.value();
            Integer max = maxStageCount.value();
            if (cur == null) {
                cur = 0;
            }
            if (max == null) {
                max = 0;
            }

            int finalMax = Math.max(max, cur);
            out.collect(Tuple2.of(ctx.getCurrentKey(), finalMax));

            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            timerRegistered.clear();
        }
    }

    /**
     * Joins stage sizes with the presence of a terminal job event.
     *
     * <p>Outputs exactly one line per finished job; jobs with no SUBMIT events get 0.
     */
    public static class EmitResultsForFinishedJobs
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Integer>, JobEvent, Tuple2<Long, Integer>> {

        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Boolean> finished;
        private transient ValueState<Boolean> timerRegistered;

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            finished = getRuntimeContext().getState(new ValueStateDescriptor<>("finished", Boolean.class));
            timerRegistered =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("timerRegistered", Boolean.class));
        }

        @Override
        public void processElement1(Tuple2<Long, Integer> value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            maxStageCount.update(value.f1);
            registerTimerIfNeeded(ctx);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            finished.update(true);
            registerTimerIfNeeded(ctx);
        }

        private void registerTimerIfNeeded(Context ctx) throws Exception {
            Boolean registered = timerRegistered.value();
            if (registered == null || !registered) {
                ctx.timerService().registerEventTimeTimer(END_OF_INPUT_TIMER_TS);
                timerRegistered.update(true);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Boolean isFinished = finished.value();
            if (isFinished != null && isFinished) {
                Integer max = maxStageCount.value();
                out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0 : max));
            }

            maxStageCount.clear();
            finished.clear();
            timerRegistered.clear();
        }
    }

    /** Simple local file sink writing one tuple per line. */
    public static class LocalTupleSink extends RichSinkFunction<Tuple2<Long, Integer>> {

        private final String outputPath;
        private transient java.io.BufferedWriter writer;

        public LocalTupleSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output must be provided when no test sink is injected");
            }

            Path path = Paths.get(outputPath);
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer = Files.newBufferedWriter(
                    path,
                    StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.TRUNCATE_EXISTING,
                    StandardOpenOption.WRITE);
        }

        @Override
        public synchronized void invoke(Tuple2<Long, Integer> value, Context context) throws Exception {
            writer.write(value.toString());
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
