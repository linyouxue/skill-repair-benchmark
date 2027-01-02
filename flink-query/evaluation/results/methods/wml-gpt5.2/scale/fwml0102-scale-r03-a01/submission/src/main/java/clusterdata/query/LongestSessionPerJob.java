package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;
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
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

public class LongestSessionPerJob extends AppBase {

    private static final long END_OF_INPUT_TIMER_TS = Long.MAX_VALUE - 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException(
                    "Required parameters: --task_input <path> --job_input <path> --output <path>");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setGlobalJobParameters(params);
        env.getConfig().setAutoWatermarkInterval(1000L);

        DataStream<TaskEvent> tasks =
                env.addSource(taskSourceOrTest(new TaskEventCsvGzSource(taskInput)));
        DataStream<JobEvent> jobs =
                env.addSource(jobSourceOrTest(new JobEventCsvGzSource(jobInput)));

        WatermarkStrategy<TaskEvent> taskWms =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestampMs());

        WatermarkStrategy<JobEvent> jobWms =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestampMs());

        DataStream<TaskEvent> taskStream = tasks.assignTimestampsAndWatermarks(taskWms);
        DataStream<JobEvent> jobStream = jobs.assignTimestampsAndWatermarks(jobWms);

        DataStream<Tuple2<Long, Integer>> stageCounts =
                taskStream
                        .filter(e -> e.eventType == TaskEvent.SUBMIT_EVENT)
                        .keyBy(e -> e.jobId)
                        .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                        .aggregate(new CountAgg(), new StageCountWindowFn())
                        .returns(Types.TUPLE(Types.LONG, Types.INT));

        DataStream<Tuple2<Long, Integer>> terminalJobs =
                jobStream
                        .filter(JobEvent::isTerminal)
                        .map(e -> Tuple2.of(e.jobId, 0))
                        .returns(Types.TUPLE(Types.LONG, Types.INT));

        DataStream<Tuple2<Long, Integer>> longestStagePerTerminalJob =
                stageCounts
                        .union(terminalJobs)
                        .keyBy(t -> t.f0)
                        .process(new FinalMaxProcessFn())
                        .returns(Types.TUPLE(Types.LONG, Types.INT));

        @SuppressWarnings("unchecked")
        SinkFunction<Tuple2<Long, Integer>> sink =
                (SinkFunction<Tuple2<Long, Integer>>) sinkOrTest(new LocalFileSink<>(outputPath));

        longestStagePerTerminalJob.addSink(sink).setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class TaskEventCsvGzSource extends RichSourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        private TaskEventCsvGzSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            Path p = Path.of(path);
            try (InputStream fis = Files.newInputStream(p);
                    GZIPInputStream gis = new GZIPInputStream(fis);
                    BufferedReader br =
                            new BufferedReader(new InputStreamReader(gis, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent ev = TaskEvent.fromCsv(line);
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

    private static final class JobEventCsvGzSource extends RichSourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        private JobEventCsvGzSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            Path p = Path.of(path);
            try (InputStream fis = Files.newInputStream(p);
                    GZIPInputStream gis = new GZIPInputStream(fis);
                    BufferedReader br =
                            new BufferedReader(new InputStreamReader(gis, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent ev = JobEvent.fromCsv(line);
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

    private static final class CountAgg implements AggregateFunction<TaskEvent, Integer, Integer> {
        @Override
        public Integer createAccumulator() {
            return 0;
        }

        @Override
        public Integer add(TaskEvent value, Integer accumulator) {
            return accumulator + 1;
        }

        @Override
        public Integer getResult(Integer accumulator) {
            return accumulator;
        }

        @Override
        public Integer merge(Integer a, Integer b) {
            return a + b;
        }
    }

    private static final class StageCountWindowFn
            extends ProcessWindowFunction<Integer, Tuple2<Long, Integer>, Long, TimeWindow> {
        @Override
        public void process(
                Long jobId,
                Context ctx,
                Iterable<Integer> elements,
                Collector<Tuple2<Long, Integer>> out) {
            out.collect(Tuple2.of(jobId, elements.iterator().next()));
        }
    }

    private static final class FinalMaxProcessFn
            extends KeyedProcessFunction<Long, Tuple2<Long, Integer>, Tuple2<Long, Integer>> {
        private transient ValueState<Integer> maxCount;
        private transient ValueState<Boolean> terminalSeen;
        private transient ValueState<Boolean> timerRegistered;

        @Override
        public void open(Configuration parameters) {
            maxCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("maxCount", Integer.class));
            terminalSeen =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("terminalSeen", Boolean.class));
            timerRegistered =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("timerRegistered", Boolean.class));
        }

        @Override
        public void processElement(
                Tuple2<Long, Integer> value,
                Context ctx,
                Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Integer currentMax = maxCount.value();
            if (currentMax == null || value.f1 > currentMax) {
                maxCount.update(value.f1);
            }
            if (value.f1 == 0) {
                terminalSeen.update(true);
            }

            Boolean reg = timerRegistered.value();
            if (reg == null || !reg) {
                ctx.timerService().registerEventTimeTimer(END_OF_INPUT_TIMER_TS);
                timerRegistered.update(true);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Boolean term = terminalSeen.value();
            if (term != null && term) {
                Integer m = maxCount.value();
                out.collect(Tuple2.of(ctx.getCurrentKey(), m == null ? 0 : m));
            }
            maxCount.clear();
            terminalSeen.clear();
            timerRegistered.clear();
        }
    }

    private static final class LocalFileSink<T> extends RichSinkFunction<T> {
        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path p = Path.of(outputPath);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer =
                    Files.newBufferedWriter(
                            p,
                            StandardCharsets.UTF_8,
                            StandardOpenOption.CREATE,
                            StandardOpenOption.TRUNCATE_EXISTING,
                            StandardOpenOption.WRITE);
        }

        @Override
        public void invoke(T value, Context context) throws Exception {
            writer.write(value.toString());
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
