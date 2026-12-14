package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.util.Collector;
import org.apache.flink.api.java.utils.ParameterTool;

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
        final long gapUs = sesssize * 1_000_000L;

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("task_input is required when no test source is provided");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("job_input is required when no test source is provided");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("output is required when no test sink is provided");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setAutoWatermarkInterval(1000L);


        DataStream<TaskEvent> tasks = env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)));
        DataStream<JobEvent> jobs = env.addSource(jobSourceOrTest(new JobEventSource(jobInput)));

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestamp);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestamp);

        DataStream<TaskEvent> submitTasks = tasks
                .assignTimestampsAndWatermarks(taskWatermarks)
                .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT);

        DataStream<JobEvent> finishedJobs = jobs
                .assignTimestampsAndWatermarks(jobWatermarks)
                .filter(JobEvent::isTerminalEvent);

        DataStream<String> output = submitTasks
                .connect(finishedJobs)
                .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                .process(new LongestStageWhenJobFinished(gapUs));

        output
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStageWhenJobFinished
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long gapUs;

        private transient ValueState<Long> lastSubmitTsMs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;

        private transient ValueState<Boolean> jobFinished;
        private transient ValueState<Long> jobFinishTsMs;
        private transient ValueState<Long> outputTimerTs;
        private transient ValueState<Boolean> emitted;

        private LongestStageWhenJobFinished(long gapUs) {
            this.gapUs = gapUs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTsMs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));

            jobFinished = getRuntimeContext().getState(new ValueStateDescriptor<>("jobFinished", Boolean.class));
            jobFinishTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobFinishTsMs", Long.class));
            outputTimerTs = getRuntimeContext().getState(new ValueStateDescriptor<>("outputTimerTs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent event, Context ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long ts = ctx.timestamp();

            Long finishTs = jobFinishTsMs.value();
            if (Boolean.TRUE.equals(jobFinished.value()) && finishTs != null && ts > finishTs) {
                return;
            }

            Long lastTs = lastSubmitTsMs.value();
            int stageCount = valueOrDefault(currentStageCount.value(), 0);
            int maxCount = valueOrDefault(maxStageCount.value(), 0);

            if (lastTs == null || stageCount == 0) {
                stageCount = 1;
            } else if (ts - lastTs < gapUs) {
                stageCount++;
            } else {
                if (stageCount > maxCount) {
                    maxCount = stageCount;
                }
                stageCount = 1;
            }

            lastSubmitTsMs.update(ts);
            currentStageCount.update(stageCount);
            maxStageCount.update(maxCount);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long ts = ctx.timestamp();

            jobFinished.update(true);
            Long prevFinishTs = jobFinishTsMs.value();
            if (prevFinishTs == null || ts > prevFinishTs) {
                jobFinishTsMs.update(ts);
            }

            long finish = valueOrDefault(jobFinishTsMs.value(), ts);
            rescheduleOutputTimer(ctx, finish);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long outTs = outputTimerTs.value();
            if (outTs == null || timestamp != outTs) {
                return;
            }
            if (!Boolean.TRUE.equals(jobFinished.value()) || Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            int stageCount = valueOrDefault(currentStageCount.value(), 0);
            int maxCount = valueOrDefault(maxStageCount.value(), 0);
            if (stageCount > maxCount) {
                maxCount = stageCount;
            }

            out.collect("(" + ctx.getCurrentKey() + "," + maxCount + ")");
            emitted.update(true);

            lastSubmitTsMs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobFinished.clear();
            jobFinishTsMs.clear();
            outputTimerTs.clear();
        }

        private void rescheduleOutputTimer(Context ctx, long newTimerTs) throws Exception {
            Long existing = outputTimerTs.value();
            if (existing != null) {
                if (existing == newTimerTs) {
                    return;
                }
                ctx.timerService().deleteEventTimeTimer(existing);
            }
            ctx.timerService().registerEventTimeTimer(newTimerTs);
            outputTimerTs.update(newTimerTs);
        }

        private static int valueOrDefault(Integer v, int defaultValue) {
            return v == null ? defaultValue : v;
        }

        private static long valueOrDefault(Long v, long defaultValue) {
            return v == null ? defaultValue : v;
        }
    }

    private static final class TaskEventSource extends RichSourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is null");
            }
            try (BufferedReader reader = openPossiblyGzipped(path)) {
                String line;
                while (running && (line = reader.readLine()) != null) {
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

    private static final class JobEventSource extends RichSourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is null");
            }
            try (BufferedReader reader = openPossiblyGzipped(path)) {
                String line;
                while (running && (line = reader.readLine()) != null) {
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

    private static BufferedReader openPossiblyGzipped(String filePath) throws IOException {
        InputStream in = new FileInputStream(filePath);
        if (filePath.endsWith(".gz")) {
            in = new GZIPInputStream(in);
        }
        return new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
    }

    private static final class LocalTextFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output is null");
            }
            Path p = Paths.get(outputPath);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer = Files.newBufferedWriter(
                    p,
                    StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.TRUNCATE_EXISTING);
        }

        @Override
        public synchronized void invoke(String value, Context context) throws Exception {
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
