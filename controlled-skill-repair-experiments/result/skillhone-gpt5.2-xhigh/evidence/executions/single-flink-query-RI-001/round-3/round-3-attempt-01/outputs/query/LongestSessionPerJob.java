package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.JobEventSource;
import clusterdata.utils.LocalTextFileSink;
import clusterdata.utils.TaskEventSource;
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
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

import java.time.Duration;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input, --job_input, --output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forBoundedOutOfOrderness(Duration.ofMinutes(1))
                .withTimestampAssigner((event, previous) -> event.timestampMs);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forBoundedOutOfOrderness(Duration.ofMinutes(1))
                .withTimestampAssigner((event, previous) -> event.timestampMs);

        DataStream<TaskEvent> tasks = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> jobs = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<Tuple2<Long, Integer>> stageCounts = tasks
                .filter(e -> e.eventType == TaskEvent.SUBMIT)
                .keyBy(new KeySelector<TaskEvent, Long>() {
                    @Override
                    public Long getKey(TaskEvent value) {
                        return value.jobId;
                    }
                })
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new SubmitCountAgg(), new EmitStageCount());

        DataStream<Tuple2<Long, Long>> completedJobs = jobs
                .filter(JobEvent::isTerminal)
                .map(new MapFunction<JobEvent, Tuple2<Long, Long>>() {
                    @Override
                    public Tuple2<Long, Long> map(JobEvent e) {
                        return Tuple2.of(e.jobId, e.timestampMs);
                    }
                });

        DataStream<Tuple2<Long, Integer>> longestStagePerFinishedJob = stageCounts
                .connect(completedJobs)
                .keyBy(new KeySelector<Tuple2<Long, Integer>, Long>() {
                    @Override
                    public Long getKey(Tuple2<Long, Integer> value) {
                        return value.f0;
                    }
                }, new KeySelector<Tuple2<Long, Long>, Long>() {
                    @Override
                    public Long getKey(Tuple2<Long, Long> value) {
                        return value.f0;
                    }
                })
                .process(new EmitLongestStageOnJobCompletion(sesssize));

        DataStream<String> outputLines = longestStagePerFinishedJob
                .map(new MapFunction<Tuple2<Long, Integer>, String>() {
                    @Override
                    public String map(Tuple2<Long, Integer> value) {
                        return value.toString();
                    }
                });

        SinkFunction<String> sink = new LocalTextFileSink(outputPath);
        outputLines.addSink((SinkFunction<String>) sinkOrTest(sink)).setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class SubmitCountAgg implements AggregateFunction<TaskEvent, Integer, Integer> {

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

    private static class EmitStageCount extends ProcessWindowFunction<Integer, Tuple2<Long, Integer>, Long, TimeWindow> {

        @Override
        public void process(Long jobId, Context context, Iterable<Integer> counts, Collector<Tuple2<Long, Integer>> out) {
            Integer count = counts.iterator().next();
            out.collect(Tuple2.of(jobId, count));
        }
    }

    private static class EmitLongestStageOnJobCompletion
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Integer>, Tuple2<Long, Long>, Tuple2<Long, Integer>> {

        private final long inactivityGapMs;

        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> emitTimer;
        private transient ValueState<Boolean> completionSeen;

        private EmitLongestStageOnJobCompletion(int inactivityGapSeconds) {
            this.inactivityGapMs = inactivityGapSeconds * 1000L;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            emitTimer = getRuntimeContext().getState(new ValueStateDescriptor<>("emitTimer", Long.class));
            completionSeen = getRuntimeContext().getState(new ValueStateDescriptor<>("completionSeen", Boolean.class));
        }

        @Override
        public void processElement1(Tuple2<Long, Integer> stageCount, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Integer cur = maxStageCount.value();
            if (cur == null || stageCount.f1 > cur) {
                maxStageCount.update(stageCount.f1);
            }
        }

        @Override
        public void processElement2(Tuple2<Long, Long> completion, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(completionSeen.value())) {
                return;
            }
            completionSeen.update(true);

            long fireAt = completion.f1 + inactivityGapMs;
            emitTimer.update(fireAt);
            ctx.timerService().registerEventTimeTimer(fireAt);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long expected = emitTimer.value();
            if (expected == null || expected.longValue() != timestamp) {
                return;
            }

            Integer max = maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0 : max));

            maxStageCount.clear();
            emitTimer.clear();
        }
    }
}
