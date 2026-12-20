package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.KeyedStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.URI;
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
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssizeSeconds = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input --job_input --output");
        }

        long gapMillis = sesssizeSeconds * 1000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setAutoWatermarkInterval(50L);

        DataStream<TaskEvent> taskEvents = env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)));
        DataStream<JobEvent> jobEvents = env.addSource(jobSourceOrTest(new JobEventSource(jobInput)));

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMillis());

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMillis());

        DataStream<TaskEvent> taskEventsWithWatermarks = taskEvents.assignTimestampsAndWatermarks(taskWatermarks);
        DataStream<JobEvent> jobEventsWithWatermarks = jobEvents.assignTimestampsAndWatermarks(jobWatermarks);

        KeyedStream<TaskEvent, Long> taskSubmits = taskEventsWithWatermarks
                .filter(TaskEvent::isSubmit)
                .keyBy(TaskEvent::getJobId);

        KeyedStream<JobEvent, Long> finishedJobs = jobEventsWithWatermarks
                .filter(JobEvent::isTerminal)
                .keyBy(JobEvent::getJobId);

        DataStream<String> results = taskSubmits
                .connect(finishedJobs)
                .process(new LongestStageOnJobFinish(gapMillis));

        results
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>) sinkOrTest(new LocalFileSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStageOnJobFinish extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long gapMillis;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> finishTs;
        private transient ValueState<Boolean> emitted;

        private LongestStageOnJobFinish(long gapMillis) {
            this.gapMillis = gapMillis;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            finishTs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent taskEvent, Context ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long finish = finishTs.value();
            long ts = taskEvent.getTimestampMillis();
            if (finish != null && ts > finish) {
                return;
            }

            Long last = lastSubmitTs.value();
            Integer current = currentStageCount.value();
            if (current == null) {
                current = 0;
            }

            if (last != null && ts - last >= gapMillis) {
                current = 0;
            }

            current += 1;
            currentStageCount.update(current);
            lastSubmitTs.update(ts);

            Integer max = maxStageCount.value();
            if (max == null || current > max) {
                maxStageCount.update(current);
            }
        }

        @Override
        public void processElement2(JobEvent jobEvent, Context ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }
            if (!jobEvent.isTerminal()) {
                return;
            }

            long ts = jobEvent.getTimestampMillis();
            Long currentFinish = finishTs.value();
            if (currentFinish != null && ts >= currentFinish) {
                return;
            }

            if (currentFinish != null) {
                ctx.timerService().deleteEventTimeTimer(currentFinish);
            }

            finishTs.update(ts);
            ctx.timerService().registerEventTimeTimer(ts);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long finish = finishTs.value();
            if (finish == null || finish != timestamp) {
                return;
            }

            Integer max = maxStageCount.value();
            if (max == null) {
                max = 0;
            }

            out.collect("(" + ctx.getCurrentKey() + "," + max + ")");

            emitted.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTs.clear();
        }
    }

    private static final class TaskEventSource implements SourceFunction<TaskEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private TaskEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            Path path = toLocalPath(inputPath);
            InputStream raw = Files.newInputStream(path);
            InputStream in = inputPath.endsWith(".gz") ? new GZIPInputStream(raw) : raw;

            try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent evt = TaskEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(evt);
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

        private final String inputPath;
        private volatile boolean running = true;

        private JobEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            Path path = toLocalPath(inputPath);
            InputStream raw = Files.newInputStream(path);
            InputStream in = inputPath.endsWith(".gz") ? new GZIPInputStream(raw) : raw;

            try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent evt = JobEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collect(evt);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient java.io.BufferedWriter writer;

        private LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path path = toLocalPath(outputPath);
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

    private static Path toLocalPath(String path) {
        if (path.startsWith("file:")) {
            return Paths.get(URI.create(path));
        }
        return Paths.get(path);
    }
}
