package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.BufferedWriter;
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
        final int sesssizeSeconds = params.getInt("sesssize", 600);

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setGlobalJobParameters(params);

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestampMillis());

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestampMillis());

        DataStream<TaskEvent> taskEvents = env
                .addSource(taskSourceOrTest(new GzipTaskEventSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<Tuple2<Long, Long>> stageCounts = taskEvents
                .filter(TaskEvent::isSubmit)
                .name("task-submit-events")
                .keyBy(e -> e.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssizeSeconds)))
                .aggregate(new CountAgg(), new StageCountWindowFunction())
                .name("stage-counts");

        DataStream<JobEvent> jobEvents = env
                .addSource(jobSourceOrTest(new GzipJobEventSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<Tuple2<Long, Long>> jobFinishes = jobEvents
                .filter(JobEvent::isTerminal)
                .name("job-terminal-events")
                .map(e -> Tuple2.of(e.jobId, e.timestampMillis()))
                .returns(Types.TUPLE(Types.LONG, Types.LONG));

        DataStream<Tuple2<Long, Long>> result = stageCounts
                .connect(jobFinishes)
                .keyBy(sc -> sc.f0, jf -> jf.f0)
                .process(new EmitLongestStageAfterFinish(sesssizeSeconds * 1000L))
                .name("longest-stage-per-job");

        DataStream<String> outputLines = result
                .map(t -> "(" + t.f0 + "," + t.f1 + ")")
                .returns(Types.STRING);

        outputLines
                .addSink((SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .name("output-sink")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {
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

    private static final class StageCountWindowFunction
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {

        @Override
        public void process(Long jobId, Context context, Iterable<Long> elements, Collector<Tuple2<Long, Long>> out) {
            Long count = elements.iterator().next();
            out.collect(Tuple2.of(jobId, count == null ? 0L : count));
        }
    }

    private static final class EmitLongestStageAfterFinish
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, Tuple2<Long, Long>, Tuple2<Long, Long>> {

        private final long sessionGapMillis;

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTimeMillis;
        private transient ValueState<Long> emitAtMillis;
        private transient ValueState<Boolean> emitted;

        private EmitLongestStageAfterFinish(long sessionGapMillis) {
            this.sessionGapMillis = sessionGapMillis;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTimeMillis = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTimeMillis", Long.class));
            emitAtMillis = getRuntimeContext().getState(new ValueStateDescriptor<>("emitAtMillis", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(Tuple2<Long, Long> stageCount, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }
            Long currentMax = maxStageCount.value();
            if (currentMax == null || stageCount.f1 > currentMax) {
                maxStageCount.update(stageCount.f1);
            }
        }

        @Override
        public void processElement2(Tuple2<Long, Long> finish, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long prevFinish = finishTimeMillis.value();
            long finishMs = (prevFinish == null) ? finish.f1 : Math.max(prevFinish, finish.f1);
            finishTimeMillis.update(finishMs);

            long emitTime = finishMs + sessionGapMillis;
            Long prevEmitTime = emitAtMillis.value();
            if (prevEmitTime == null || prevEmitTime != emitTime) {
                emitAtMillis.update(emitTime);
                ctx.timerService().registerEventTimeTimer(emitTime);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long scheduled = emitAtMillis.value();
            if (scheduled == null || scheduled != timestamp) {
                return;
            }

            Long max = maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0L : max));
            emitted.update(true);
            maxStageCount.clear();
            finishTimeMillis.clear();
            emitAtMillis.clear();
        }
    }

    private static final class LocalTextFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path p = Paths.get(path);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer = Files.newBufferedWriter(p, StandardCharsets.UTF_8);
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

    private static final class GzipTaskEventSource implements SourceFunction<TaskEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private GzipTaskEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream fileIn = Files.newInputStream(Paths.get(inputPath));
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
                synchronized (ctx.getCheckpointLock()) {
                    ctx.emitWatermark(new Watermark(Long.MAX_VALUE));
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class GzipJobEventSource implements SourceFunction<JobEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private GzipJobEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream fileIn = Files.newInputStream(Paths.get(inputPath));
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
                synchronized (ctx.getCheckpointLock()) {
                    ctx.emitWatermark(new Watermark(Long.MAX_VALUE));
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }
}
