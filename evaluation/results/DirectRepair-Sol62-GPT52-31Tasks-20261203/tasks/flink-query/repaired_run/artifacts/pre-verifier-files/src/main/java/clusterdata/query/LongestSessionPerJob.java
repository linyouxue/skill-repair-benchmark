package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.JobEventSource;
import clusterdata.utils.LocalTextFileSink;
import clusterdata.utils.TaskEventSource;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.util.Collector;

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
            throw new IllegalArgumentException(
                    "Required parameters: --task_input <path> --job_input <path> --output <path>");
        }

        long gapMicros = sesssize * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> tasks =
                env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                        .assignTimestampsAndWatermarks(
                                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                        .withTimestampAssigner((e, ts) -> e.timestamp));

        DataStream<JobEvent> jobs =
                env.addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                        .assignTimestampsAndWatermarks(
                                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                        .withTimestampAssigner((e, ts) -> e.timestamp));

        DataStream<Tuple2<Long, Integer>> longestStagePerJob =
                tasks.connect(jobs)
                        .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                        .process(new LongestStageAfterJobFinish(gapMicros));

        DataStream<String> outputLines =
                longestStagePerJob.map(
                        (MapFunction<Tuple2<Long, Integer>, String>)
                                value -> "(" + value.f0 + "," + value.f1 + ")");

        outputLines
                .addSink((SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    public static class LongestStageAfterJobFinish
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentSessionCount;
        private transient ValueState<Integer> maxSessionCount;
        private transient ValueState<Long> finishTs;
        private transient ValueState<Long> finishTimerTs;

        public LongestStageAfterJobFinish(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentSessionCount =
                    getRuntimeContext()
                            .getState(
                                    new ValueStateDescriptor<>(
                                            "currentSessionCount", Integer.class));
            maxSessionCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("maxSessionCount", Integer.class));
            finishTs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("finishTs", Long.class));
            finishTimerTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("finishTimerTs", Long.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (value.eventType != TaskEvent.SUBMIT) {
                return;
            }

            Long finish = finishTs.value();
            if (finish != null && value.timestamp > finish) {
                return;
            }

            Long last = lastSubmitTs.value();
            Integer cur = currentSessionCount.value();
            Integer max = maxSessionCount.value();

            int curCount = cur == null ? 0 : cur;
            int maxCount = max == null ? 0 : max;

            if (last == null) {
                curCount = 1;
            } else if (value.timestamp - last >= gapMicros) {
                maxCount = Math.max(maxCount, curCount);
                curCount = 1;
            } else {
                curCount += 1;
            }

            lastSubmitTs.update(value.timestamp);
            currentSessionCount.update(curCount);
            maxSessionCount.update(maxCount);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (value.eventType != JobEvent.FINISH) {
                return;
            }

            Long previousFinish = finishTs.value();
            if (previousFinish != null && previousFinish >= value.timestamp) {
                return;
            }

            Long previousTimer = finishTimerTs.value();
            if (previousTimer != null) {
                ctx.timerService().deleteEventTimeTimer(previousTimer);
            }

            finishTs.update(value.timestamp);
            finishTimerTs.update(value.timestamp);
            ctx.timerService().registerEventTimeTimer(value.timestamp);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Long finish = finishTs.value();
            if (finish == null || finish.longValue() != timestamp) {
                return;
            }

            Integer cur = currentSessionCount.value();
            Integer max = maxSessionCount.value();

            int curCount = cur == null ? 0 : cur;
            int maxCount = max == null ? 0 : max;

            out.collect(Tuple2.of(ctx.getCurrentKey(), Math.max(maxCount, curCount)));

            lastSubmitTs.clear();
            currentSessionCount.clear();
            maxSessionCount.clear();
            finishTs.clear();
            finishTimerTs.clear();
        }
    }
}
