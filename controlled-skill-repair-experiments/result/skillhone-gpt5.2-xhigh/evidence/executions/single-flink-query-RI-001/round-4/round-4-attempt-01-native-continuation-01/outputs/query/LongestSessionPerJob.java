package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Serializable;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setGlobalJobParameters(params);

        SingleOutputStreamOperator<TaskEvent> tasks = env
                .addSource(taskSourceOrTest(new GzipTaskEventSource(taskInput)))
                .filter(e -> e != null)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMillis()));

        DataStream<StageCount> stageCounts = tasks
                .filter(TaskEvent::isSubmit)
                .keyBy(TaskEvent::getJobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountAgg(), new StageCountWindowFn());

        SingleOutputStreamOperator<JobEvent> jobs = env
                .addSource(jobSourceOrTest(new GzipJobEventSource(jobInput)))
                .filter(e -> e != null)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMillis()));

        DataStream<JobEvent> jobFinished = jobs.filter(JobEvent::isTerminal);

        DataStream<Tuple2<Long, Long>> result = stageCounts
                .keyBy(sc -> sc.jobId)
                .connect(jobFinished.keyBy(JobEvent::getJobId))
                .process(new EmitMaxStageOnFinish(sesssize * 1000L));

        DataStream<String> outLines = result.map(t -> "(" + t.f0 + "," + t.f1 + ")");
        outLines
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>)
                        sinkOrTest(new LocalFileSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    public static final class StageCount implements Serializable {
        public long jobId;
        public long count;

        public StageCount() {
        }

        public StageCount(long jobId, long count) {
            this.jobId = jobId;
            this.count = count;
        }
    }

    public static final class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {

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

    public static final class StageCountWindowFn extends ProcessWindowFunction<Long, StageCount, Long, TimeWindow> {

        @Override
        public void process(Long key, Context context, Iterable<Long> elements, Collector<StageCount> out) {
            Long count = elements.iterator().next();
            if (count != null) {
                out.collect(new StageCount(key, count));
            }
        }
    }

    public static final class EmitMaxStageOnFinish
            extends KeyedCoProcessFunction<Long, StageCount, JobEvent, Tuple2<Long, Long>> {

        private final long gapMillis;

        private transient ValueState<Long> maxStage;
        private transient ValueState<Long> finishTs;

        public EmitMaxStageOnFinish(long gapMillis) {
            this.gapMillis = gapMillis;
        }

        @Override
        public void open(Configuration parameters) {
            maxStage = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStage", Long.class));
            finishTs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTs", Long.class));
        }

        @Override
        public void processElement1(StageCount value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (value == null) {
                return;
            }

            Long cur = maxStage.value();
            if (cur == null || value.count > cur) {
                maxStage.update(value.count);
            }
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (value == null || !value.isTerminal()) {
                return;
            }

            if (finishTs.value() != null) {
                return;
            }

            long ts = value.getTimestampMillis();
            finishTs.update(ts);
            ctx.timerService().registerEventTimeTimer(ts + gapMillis + 1L);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long max = maxStage.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0L : max));
            maxStage.clear();
            finishTs.clear();
        }
    }

    public static final class LocalFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        public LocalFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("output is null");
            }

            File file = new File(path);
            File parent = file.getParentFile();
            if (parent != null && !parent.exists()) {
                parent.mkdirs();
            }
            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(file, false), StandardCharsets.UTF_8));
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

    public static final class GzipTaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        public GzipTaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is null");
            }

            try (InputStream fileIn = new FileInputStream(path);
                 InputStream gzipIn = new GZIPInputStream(fileIn);
                 BufferedReader br = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    TaskEvent event = TaskEvent.fromCsvLine(line);
                    if (event != null) {
                        synchronized (ctx.getCheckpointLock()) {
                            ctx.collect(event);
                        }
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    public static final class GzipJobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        public GzipJobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is null");
            }

            try (InputStream fileIn = new FileInputStream(path);
                 InputStream gzipIn = new GZIPInputStream(fileIn);
                 BufferedReader br = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    JobEvent event = JobEvent.fromCsvLine(line);
                    if (event != null) {
                        synchronized (ctx.getCheckpointLock()) {
                            ctx.collect(event);
                        }
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }
}
