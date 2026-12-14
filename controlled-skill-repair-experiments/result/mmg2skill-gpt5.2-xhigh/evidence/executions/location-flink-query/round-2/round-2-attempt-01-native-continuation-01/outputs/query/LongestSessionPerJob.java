package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.functions.KeySelector;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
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
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Missing required parameters: --task_input --job_input --output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forBoundedOutOfOrderness(Duration.ofMinutes(1))
                .withTimestampAssigner((event, previousTimestamp) -> event.timestamp);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forBoundedOutOfOrderness(Duration.ofMinutes(1))
                .withTimestampAssigner((event, previousTimestamp) -> event.timestamp);

        DataStream<TaskEvent> taskEventsStream = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> jobEventsStream = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<Tuple2<Long, Long>> stageCounts = taskEventsStream
                .filter(TaskEvent::isSubmit)
                .keyBy(e -> e.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountAgg(), new StageCountWindowFunction());

        DataStream<Long> terminalJobs = jobEventsStream
                .filter(JobEvent::isTerminal)
                .map(new JobIdMapper())
                .name("terminal-jobs");

        DataStream<Tuple2<Long, Long>> longestStagePerFinishedJob = stageCounts
                .connect(terminalJobs)
                .keyBy(new StageJobIdKeySelector(), new IdentityKeySelector())
                .process(new EmitOnEndIfTerminal());

        @SuppressWarnings("unchecked")
        SinkFunction<Tuple2<Long, Long>> sink = (SinkFunction<Tuple2<Long, Long>>) sinkOrTest(new Tuple2FileSink(outputPath));
        longestStagePerFinishedJob
                .addSink(sink)
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class TaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream fileIn = new FileInputStream(path);
                 InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    line = line.trim();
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

    private static final class JobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream fileIn = new FileInputStream(path);
                 InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    line = line.trim();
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

    private static final class JobIdMapper implements MapFunction<JobEvent, Long> {
        @Override
        public Long map(JobEvent value) {
            return value.jobId;
        }
    }

    private static final class StageJobIdKeySelector implements KeySelector<Tuple2<Long, Long>, Long> {
        @Override
        public Long getKey(Tuple2<Long, Long> value) {
            return value.f0;
        }
    }

    private static final class IdentityKeySelector implements KeySelector<Long, Long> {
        @Override
        public Long getKey(Long value) {
            return value;
        }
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

    private static final class StageCountWindowFunction extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {
        @Override
        public void process(Long jobId, Context context, Iterable<Long> elements, Collector<Tuple2<Long, Long>> out) {
            long count = elements.iterator().next();
            out.collect(Tuple2.of(jobId, count));
        }
    }

    private static final class EmitOnEndIfTerminal extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, Long, Tuple2<Long, Long>> {
        private static final long END_OF_STREAM_TIMER = Long.MAX_VALUE - 1;

        private transient ValueState<Long> maxStageSize;
        private transient ValueState<Boolean> terminal;
        private transient ValueState<Boolean> timerRegistered;

        @Override
        public void open(Configuration parameters) {
            maxStageSize = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageSize", Long.class));
            terminal = getRuntimeContext().getState(new ValueStateDescriptor<>("terminal", Boolean.class));
            timerRegistered = getRuntimeContext().getState(new ValueStateDescriptor<>("timerRegistered", Boolean.class));
        }

        @Override
        public void processElement1(Tuple2<Long, Long> value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long currentMax = maxStageSize.value();
            if (currentMax == null || value.f1 > currentMax) {
                maxStageSize.update(value.f1);
            }
            registerTimerIfNeeded(ctx);
        }

        @Override
        public void processElement2(Long value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            terminal.update(true);
            registerTimerIfNeeded(ctx);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Boolean isTerminal = terminal.value();
            if (isTerminal != null && isTerminal) {
                Long max = maxStageSize.value();
                out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0L : max));
            }

            maxStageSize.clear();
            terminal.clear();
            timerRegistered.clear();
        }

        private void registerTimerIfNeeded(Context ctx) throws Exception {
            Boolean reg = timerRegistered.value();
            if (reg == null || !reg) {
                ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER);
                timerRegistered.update(true);
            }
        }
    }

    private static final class Tuple2FileSink extends RichSinkFunction<Tuple2<Long, Long>> {
        private final String outputPath;
        private transient BufferedWriter writer;

        private Tuple2FileSink(String outputPath) {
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
        public void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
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
