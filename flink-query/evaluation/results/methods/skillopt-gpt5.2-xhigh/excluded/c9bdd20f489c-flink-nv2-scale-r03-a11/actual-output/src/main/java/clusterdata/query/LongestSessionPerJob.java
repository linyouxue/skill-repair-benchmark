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
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (AppBase.taskEvents == null && taskInput == null) {
            throw new IllegalArgumentException("Missing required parameter: --task_input");
        }
        if (AppBase.jobEvents == null && jobInput == null) {
            throw new IllegalArgumentException("Missing required parameter: --job_input");
        }
        if (AppBase.out == null && outputPath == null) {
            throw new IllegalArgumentException("Missing required parameter: --output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskEventsStream = env.addSource(taskSourceOrTest(new GzipTaskEventSource(taskInput)));
        DataStream<TaskEvent> submitEvents = taskEventsStream
                .filter(TaskEvent::isSubmitEvent)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMillis()));

        DataStream<JobEvent> jobEventsStream = env.addSource(jobSourceOrTest(new GzipJobEventSource(jobInput)));
        DataStream<JobEvent> terminalJobEvents = jobEventsStream
                .filter(JobEvent::isTerminalEvent)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMillis()));

        long gapMillis = sesssize * 1_000L;

        SingleOutputStreamOperator<String> output = submitEvents
                .keyBy(TaskEvent::getJobId)
                .connect(terminalJobEvents.keyBy(JobEvent::getJobId))
                .process(new LongestStagePerJob(gapMillis));

        output
                .addSink(sinkOrTest(new LocalTextSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerJob extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long gapMillis;

        private transient ValueState<Long> lastSubmitTsMillis;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> jobEndTsMillis;

        private LongestStagePerJob(long gapMillis) {
            this.gapMillis = gapMillis;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMillis = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "lastSubmitTsMillis", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "maxStageCount", Integer.class));
            jobEndTsMillis = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "jobEndTsMillis", Long.class));
        }

        @Override
        public void processElement1(TaskEvent event, Context ctx, Collector<String> out) throws Exception {
            long tsMillis = event.getTimestampMillis();

            Long endTs = jobEndTsMillis.value();
            if (endTs != null && tsMillis > endTs) {
                return;
            }

            Long lastTs = lastSubmitTsMillis.value();
            int current = valueOrDefault(currentStageCount.value(), 0);
            int max = valueOrDefault(maxStageCount.value(), 0);

            if (lastTs != null && tsMillis - lastTs >= gapMillis) {
                max = Math.max(max, current);
                current = 0;
            }

            current += 1;

            lastSubmitTsMillis.update(tsMillis);
            currentStageCount.update(current);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<String> out) throws Exception {
            if (!event.isTerminalEvent()) {
                return;
            }

            Long existingEndTs = jobEndTsMillis.value();
            if (existingEndTs != null) {
                return;
            }

            long endTs = event.getTimestampMillis();
            jobEndTsMillis.update(endTs);
            ctx.timerService().registerEventTimeTimer(endTs + 1);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long endTs = jobEndTsMillis.value();
            if (endTs == null || timestamp != endTs + 1) {
                return;
            }

            int current = valueOrDefault(currentStageCount.value(), 0);
            int max = valueOrDefault(maxStageCount.value(), 0);
            max = Math.max(max, current);

            out.collect("(" + ctx.getCurrentKey() + "," + max + ")");

            lastSubmitTsMillis.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTsMillis.clear();
        }

        private static <T> T valueOrDefault(T value, T defaultValue) {
            return value == null ? defaultValue : value;
        }
    }

    private static final class GzipTaskEventSource extends RichSourceFunction<TaskEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private GzipTaskEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (inputPath == null) {
                throw new IllegalArgumentException("task_input is null");
            }

            Path path = Paths.get(inputPath);
            try (InputStream fileIn = Files.newInputStream(path);
                 InputStream gzipIn = new GZIPInputStream(fileIn);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsvLine(line);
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

    private static final class GzipJobEventSource extends RichSourceFunction<JobEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private GzipJobEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (inputPath == null) {
                throw new IllegalArgumentException("job_input is null");
            }

            Path path = Paths.get(inputPath);
            try (InputStream fileIn = Files.newInputStream(path);
                 InputStream gzipIn = new GZIPInputStream(fileIn);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsvLine(line);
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

    private static final class LocalTextSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalTextSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output is null");
            }

            Path path = Paths.get(outputPath);
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer = new BufferedWriter(new OutputStreamWriter(
                    new FileOutputStream(path.toFile(), false), StandardCharsets.UTF_8));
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
