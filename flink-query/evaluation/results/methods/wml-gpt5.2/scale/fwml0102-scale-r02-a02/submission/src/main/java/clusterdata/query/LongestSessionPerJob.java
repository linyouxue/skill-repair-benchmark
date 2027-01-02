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
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileInputStream;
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

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input, --job_input, --output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskEventStream = env
                .addSource(taskSourceOrTest(new GzipTaskEventSource(taskInput)))
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMicros()));

        DataStream<JobEvent> jobEventStream = env
                .addSource(jobSourceOrTest(new GzipJobEventSource(jobInput)))
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMicros()));

        SingleOutputStreamOperator<TaskEvent> submitTasks = taskEventStream
                .filter(TaskEvent::isSubmit);

        SingleOutputStreamOperator<JobEvent> terminalJobs = jobEventStream
                .filter(JobEvent::isTerminal);

        SingleOutputStreamOperator<String> output = submitTasks
                .keyBy(TaskEvent::getJobId)
                .connect(terminalJobs.keyBy(JobEvent::getJobId))
                .process(new LongestStageOnFinish(sesssize));

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath));

        output
                .addSink(sink)
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {
        @Override
        public Long createAccumulator() {
            return 0L;
        }

        @Override
        public Long add(TaskEvent value, Long accumulator) {
            return accumulator + 1L;
        }

        @Override
        public Long getResult(Long accumulator) {
            return accumulator;
        }

        @Override
        public Long merge(Long a, Long b) {
            return a + b;
        }
    }

    private static class StageCountWindowFunction
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {

        @Override
        public void process(
                Long jobId,
                Context context,
                Iterable<Long> elements,
                Collector<Tuple2<Long, Long>> out) {
            long count = elements.iterator().next();
            out.collect(Tuple2.of(jobId, count));
        }
    }

    private static class EmitLongestStageOnFinish
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, JobEvent, String> {

        private final long sessionGapMs;
        private transient ValueState<Long> maxStageSize;
        private transient ValueState<Long> finishTimer;

        EmitLongestStageOnFinish(int sessionGapSeconds) {
            this.sessionGapMs = sessionGapSeconds * 1000L;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageSize = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("maxStageSize", Long.class));
            finishTimer = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("finishTimer", Long.class));
        }

        @Override
        public void processElement1(
                Tuple2<Long, Long> stageCount,
                Context ctx,
                Collector<String> out) throws Exception {
            long currentMax = valueOrZero(maxStageSize.value());
            if (stageCount.f1 > currentMax) {
                maxStageSize.update(stageCount.f1);
            }
        }

        @Override
        public void processElement2(
                JobEvent jobEvent,
                Context ctx,
                Collector<String> out) throws Exception {
            long newTimer = jobEvent.getTimestampMs() + sessionGapMs;
            Long existingTimer = finishTimer.value();

            if (existingTimer == null || newTimer > existingTimer) {
                if (existingTimer != null) {
                    ctx.timerService().deleteEventTimeTimer(existingTimer);
                }
                finishTimer.update(newTimer);
                ctx.timerService().registerEventTimeTimer(newTimer);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long expected = finishTimer.value();
            if (expected == null || expected != timestamp) {
                return;
            }

            long max = valueOrZero(maxStageSize.value());
            out.collect("(" + ctx.getCurrentKey() + "," + max + ")");

            maxStageSize.clear();
            finishTimer.clear();
        }

        private static long valueOrZero(Long value) {
            return value == null ? 0L : value;
        }
    }

    private static abstract class GzipCsvSource<T> implements SourceFunction<T> {

        private final String inputPath;
        private volatile boolean isRunning = true;

        protected GzipCsvSource(String inputPath) {
            this.inputPath = inputPath;
        }

        protected abstract T parse(String line);

        @Override
        public void run(SourceContext<T> ctx) throws Exception {
            try (FileInputStream fileInputStream = new FileInputStream(inputPath);
                 GZIPInputStream gzipInputStream = new GZIPInputStream(fileInputStream);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(gzipInputStream, StandardCharsets.UTF_8))) {

                String line;
                while (isRunning && (line = reader.readLine()) != null) {
                    T parsed = parse(line);
                    if (parsed != null) {
                        synchronized (ctx.getCheckpointLock()) {
                            ctx.collect(parsed);
                        }
                    }
                }
            } finally {
                if (isRunning) {
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.emitWatermark(Watermark.MAX_WATERMARK);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            isRunning = false;
        }
    }

    private static class GzipTaskEventSource extends GzipCsvSource<TaskEvent> {
        GzipTaskEventSource(String inputPath) {
            super(inputPath);
        }

        @Override
        protected TaskEvent parse(String line) {
            return TaskEvent.fromCsvLine(line);
        }
    }

    private static class GzipJobEventSource extends GzipCsvSource<JobEvent> {
        GzipJobEventSource(String inputPath) {
            super(inputPath);
        }

        @Override
        protected JobEvent parse(String line) {
            return JobEvent.fromCsvLine(line);
        }
    }

    private static class LocalTextFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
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
