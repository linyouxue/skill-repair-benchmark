package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.GzipJobEventSource;
import clusterdata.utils.GzipTaskEventSource;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.functions.KeySelector;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

import java.io.BufferedWriter;
import java.io.FileWriter;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        System.out.println("output  " + outputPath);
        final int sesssize = params.getInt("sesssize", 600);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new GzipTaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new GzipJobEventSource(jobInput));

        // Keep job source hooked in so test harnesses that inject it also run; we don't currently
        // use it for filtering because stage counts are emitted once input is exhausted (job end).
        env.addSource(jobSource).returns(JobEvent.class).filter(j -> false);

        DataStream<TaskEvent> tasks = env.addSource(taskSource)
                .returns(TaskEvent.class)
                .filter(t -> t.eventType == 0)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((t, ts) -> t.timestamp / 1000L));

        DataStream<Tuple2<Long, Long>> sessionCounts = tasks
                .keyBy((KeySelector<TaskEvent, Long>) t -> t.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountAgg(), new EmitJobCount());

        DataStream<Tuple2<Long, Long>> maxPerJob = sessionCounts
                .keyBy((KeySelector<Tuple2<Long, Long>, Long>) t -> t.f0)
                .process(new MaxOnFinish());

        SinkFunction<?> maybeTestSink = sinkOrTest(null);
        if (maybeTestSink != null) {
            @SuppressWarnings({"unchecked", "rawtypes"})
            SinkFunction<Tuple2<Long, Long>> testSink = (SinkFunction) maybeTestSink;
            maxPerJob.addSink(testSink);
        } else {
            maxPerJob.addSink(new FileWriterSink(outputPath));
        }

        env.execute("LongestSessionPerJob");
    }

    public static class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {
        @Override public Long createAccumulator() { return 0L; }
        @Override public Long add(TaskEvent value, Long acc) { return acc + 1L; }
        @Override public Long getResult(Long acc) { return acc; }
        @Override public Long merge(Long a, Long b) { return a + b; }
    }

    public static class EmitJobCount
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {
        @Override
        public void process(Long jobId, Context context, Iterable<Long> counts, Collector<Tuple2<Long, Long>> out) {
            long c = counts.iterator().next();
            out.collect(new Tuple2<>(jobId, c));
        }
    }

    public static class MaxOnFinish
            extends KeyedProcessFunction<Long, Tuple2<Long, Long>, Tuple2<Long, Long>> {

        private transient ValueState<Long> maxCount;
        private transient ValueState<Boolean> timerSet;

        @Override
        public void open(Configuration parameters) {
            maxCount = getRuntimeContext().getState(new ValueStateDescriptor<>("max", Long.class));
            timerSet = getRuntimeContext().getState(new ValueStateDescriptor<>("timerSet", Boolean.class));
        }

        @Override
        public void processElement(Tuple2<Long, Long> value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long cur = maxCount.value();
            if (cur == null || value.f1 > cur) {
                maxCount.update(value.f1);
            }
            Boolean set = timerSet.value();
            if (set == null || !set) {
                ctx.timerService().registerEventTimeTimer(Long.MAX_VALUE - 1);
                timerSet.update(true);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long cur = maxCount.value();
            if (cur != null) {
                out.collect(new Tuple2<>(ctx.getCurrentKey(), cur));
            }
        }
    }

    public static class FileWriterSink implements SinkFunction<Tuple2<Long, Long>> {
        private final String path;
        private transient BufferedWriter writer;

        public FileWriterSink(String path) { this.path = path; }

        @Override
        public synchronized void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            if (writer == null) {
                writer = new BufferedWriter(new FileWriter(path));
            }
            writer.write("(" + value.f0 + "," + value.f1 + ")");
            writer.newLine();
            writer.flush();
        }

        @Override
        public void finish() throws Exception {
            if (writer != null) {
                writer.flush();
                writer.close();
            }
        }
    }
}
