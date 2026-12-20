package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long END_OF_STREAM_TIMER_TS = Long.MAX_VALUE - 1L;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new TaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new JobEventSource(jobInput));

        DataStream<TaskEvent> tasks = env.addSource(taskSource).name("task-events").setParallelism(1);
        DataStream<JobEvent> jobs = env.addSource(jobSource).name("job-events").setParallelism(1);

        WatermarkStrategy<TaskEvent> taskWm = WatermarkStrategy
                .<TaskEvent>forBoundedOutOfOrderness(Duration.ofSeconds(1))
                .withTimestampAssigner((event, previousTimestamp) -> event.timestampMicros / 1000L);

        WatermarkStrategy<JobEvent> jobWm = WatermarkStrategy
                .<JobEvent>forBoundedOutOfOrderness(Duration.ofSeconds(1))
                .withTimestampAssigner((event, previousTimestamp) -> event.timestampMicros / 1000L);

        DataStream<TaskEvent> submitTasks = tasks
                .filter(TaskEvent::isSubmit)
                .assignTimestampsAndWatermarks(taskWm);

        DataStream<Tuple2<Long, Long>> stageCounts = submitTasks
                .keyBy(e -> e.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountSubmitsAgg(), new EmitStageCount());

        DataStream<Tuple2<Long, Long>> maxStageCountPerJob = stageCounts
                .keyBy(t -> t.f0)
                .reduce((a, b) -> a.f1 >= b.f1 ? a : b);

        DataStream<Long> finishedJobIds = jobs
                .assignTimestampsAndWatermarks(jobWm)
                .filter(JobEvent::isFinish)
                .map((MapFunction<JobEvent, Long>) e -> e.jobId)
                .returns(Long.class);

        DataStream<Tuple2<Long, Long>> results = maxStageCountPerJob
                .keyBy(t -> t.f0)
                .connect(finishedJobIds.keyBy(j -> j))
                .process(new EmitOnJobFinished());

        SinkFunction<Tuple2<Long, Long>> sink = (SinkFunction<Tuple2<Long, Long>>) sinkOrTest(new LocalFileSink(outputPath));
        results.addSink(sink).name("output").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class TaskEventSource extends RichSourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is required");
            }
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(openMaybeGzip(path), StandardCharsets.UTF_8))) {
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

    private static class JobEventSource extends RichSourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is required");
            }
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(openMaybeGzip(path), StandardCharsets.UTF_8))) {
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

    private static InputStream openMaybeGzip(String path) throws Exception {
        InputStream in = new FileInputStream(path);
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    private static class CountSubmitsAgg implements AggregateFunction<TaskEvent, Long, Long> {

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

    private static class EmitStageCount extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {

        @Override
        public void process(Long key, Context context, Iterable<Long> elements, Collector<Tuple2<Long, Long>> out) {
            Long count = elements.iterator().next();
            out.collect(Tuple2.of(key, count));
        }
    }

    private static class EmitOnJobFinished extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, Long, Tuple2<Long, Long>> {

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Boolean> finished;

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finished = getRuntimeContext().getState(new ValueStateDescriptor<>("finished", Boolean.class));
        }

        @Override
        public void processElement1(Tuple2<Long, Long> value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long current = maxStageCount.value();
            if (current == null || value.f1 > current) {
                maxStageCount.update(value.f1);
            }
            ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER_TS);
        }

        @Override
        public void processElement2(Long jobId, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            finished.update(true);
            ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER_TS);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (timestamp != END_OF_STREAM_TIMER_TS) {
                return;
            }
            if (!Boolean.TRUE.equals(finished.value())) {
                maxStageCount.clear();
                finished.clear();
                return;
            }
            Long max = maxStageCount.value();
            long result = max == null ? 0L : max;
            out.collect(Tuple2.of(ctx.getCurrentKey(), result));
            maxStageCount.clear();
            finished.clear();
        }
    }

    private static class LocalFileSink extends RichSinkFunction<Tuple2<Long, Long>> {
        private final String outputPath;
        private transient BufferedWriter writer;

        LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output path is required");
            }
            Path p = Path.of(outputPath);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer = Files.newBufferedWriter(
                    p,
                    StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.TRUNCATE_EXISTING
            );
        }

        @Override
        public void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            writer.write("(" + value.f0 + "," + value.f1 + ")");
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
