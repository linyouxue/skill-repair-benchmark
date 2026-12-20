package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.JobEventSource;
import clusterdata.utils.TaskEventSource;
import clusterdata.utils.TextFileSink;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.util.Collector;

public class LongestSessionPerJob extends AppBase {

    private static final long MICROS_PER_SECOND = 1_000_000L;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input <path> --job_input <path> --output <path>");
        }

        long sessionGapMicros = sesssize * MICROS_PER_SECOND;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, ts) -> event.timestamp);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, ts) -> event.timestamp);

        DataStream<TaskEvent> submitEvents = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .assignTimestampsAndWatermarks(taskWatermarks)
                .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT);

        DataStream<JobEvent> terminalJobEvents = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .assignTimestampsAndWatermarks(jobWatermarks)
                .filter(e -> e.eventType == JobEvent.EVENT_FINISH
                        || e.eventType == JobEvent.EVENT_FAIL
                        || e.eventType == JobEvent.EVENT_KILL);

        DataStream<String> results = submitEvents
                .connect(terminalJobEvents)
                .keyBy(t -> t.jobId, j -> j.jobId)
                .process(new LongestStagePerJobProcess(sessionGapMicros));

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new TextFileSink<>(outputPath));
        results.addSink(sink).setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerJobProcess
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long sessionGapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> completionTs;
        private transient ValueState<Boolean> emitted;

        private LongestStagePerJobProcess(long sessionGapMicros) {
            this.sessionGapMicros = sessionGapMicros;
        }

        @Override
        public void open(org.apache.flink.configuration.Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            completionTs = getRuntimeContext().getState(new ValueStateDescriptor<>("completionTs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long eventTs = ctx.timestamp();
            if (eventTs == null) {
                eventTs = value.timestamp;
            }

            Long doneTs = completionTs.value();
            if (doneTs != null && eventTs > doneTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Long curCount = currentStageCount.value();
            Long maxCount = maxStageCount.value();

            if (curCount == null) {
                curCount = 0L;
            }
            if (maxCount == null) {
                maxCount = 0L;
            }

            if (lastTs == null) {
                curCount = 1L;
            } else {
                long gap = eventTs - lastTs;
                if (gap >= sessionGapMicros) {
                    if (curCount > maxCount) {
                        maxCount = curCount;
                    }
                    curCount = 1L;
                } else {
                    curCount = curCount + 1L;
                }
            }

            lastSubmitTs.update(eventTs);
            currentStageCount.update(curCount);
            maxStageCount.update(maxCount);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long eventTs = ctx.timestamp();
            if (eventTs == null) {
                eventTs = value.timestamp;
            }

            Long existing = completionTs.value();
            if (existing == null || eventTs < existing) {
                completionTs.update(eventTs);
                ctx.timerService().registerEventTimeTimer(eventTs);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long doneTs = completionTs.value();
            if (doneTs == null || timestamp != doneTs) {
                return;
            }

            long curCount = currentStageCount.value() == null ? 0L : currentStageCount.value();
            long maxCount = maxStageCount.value() == null ? 0L : maxStageCount.value();
            long longest = Math.max(curCount, maxCount);

            out.collect("(" + ctx.getCurrentKey() + "," + longest + ")");

            emitted.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            completionTs.clear();
        }
    }
}
