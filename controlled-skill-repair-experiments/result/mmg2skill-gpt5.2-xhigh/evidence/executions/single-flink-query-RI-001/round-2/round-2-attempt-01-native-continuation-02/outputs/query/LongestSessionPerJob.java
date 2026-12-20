package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.JobEventSource;
import clusterdata.utils.LocalTextFileSink;
import clusterdata.utils.TaskEventSource;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.util.Collector;

import java.io.Serializable;

public class LongestSessionPerJob extends AppBase {

    // Google cluster trace event type ids (v2.1).
    private static final int EVENT_SUBMIT = 0;
    private static final int EVENT_FINISH = 4;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        SourceFunction<TaskEvent> taskSource = (AppBase.taskEvents != null)
                ? AppBase.taskEvents
                : new TaskEventSource(taskInput);
        SourceFunction<JobEvent> jobSource = (AppBase.jobEvents != null)
                ? AppBase.jobEvents
                : new JobEventSource(jobInput);

        DataStream<TaskEvent> taskEventsStream = env.addSource(taskSource).name("task-events");
        DataStream<JobEvent> jobEventsStream = env.addSource(jobSource).name("job-events");

        DataStream<JobEvent> terminalJobEvents = jobEventsStream
                .filter(LongestSessionPerJob::isFinishedJobEvent)
                .name("finished-job-events");

        DataStream<StageCount> stageCounts = taskEventsStream
                .filter(e -> e.eventType == EVENT_SUBMIT)
                .name("task-submit-events")
                .keyBy(TaskEvent::getJobId)
                // Trace timestamps are in microseconds; convert gap seconds -> microseconds.
                .window(EventTimeSessionWindows.withGap(Time.milliseconds(sesssize * 1_000_000L)))
                .aggregate(new CountTaskEvents(), new AttachJobId())
                .name("stage-counts");

        DataStream<String> results = stageCounts
                .keyBy(sc -> sc.jobId)
                .connect(terminalJobEvents.keyBy(JobEvent::getJobId))
                .process(new EmitLongestStageOnEnd())
                .name("emit-longest-stage");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) (AppBase.out != null
                ? AppBase.out
                : new LocalTextFileSink(outputPath));

        results.addSink(sink).setParallelism(1).name("output-sink");

        env.execute("LongestSessionPerJob");
    }

    private static boolean isFinishedJobEvent(JobEvent event) {
        return event.eventType == EVENT_FINISH;
    }

    public static class StageCount implements Serializable {
        public long jobId;
        public long count;

        public StageCount() {}

        public StageCount(long jobId, long count) {
            this.jobId = jobId;
            this.count = count;
        }
    }

    private static class CountTaskEvents implements AggregateFunction<TaskEvent, Long, Long> {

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

    private static class AttachJobId extends ProcessWindowFunction<Long, StageCount, Long, TimeWindow> {

        @Override
        public void process(Long key, Context context, Iterable<Long> elements, Collector<StageCount> out) {
            Long count = elements.iterator().hasNext() ? elements.iterator().next() : 0L;
            out.collect(new StageCount(key, count));
        }
    }

    private static class EmitLongestStageOnEnd extends KeyedCoProcessFunction<Long, StageCount, JobEvent, String> {

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Boolean> finished;
        private transient ValueState<Boolean> emitted;

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finished = getRuntimeContext().getState(new ValueStateDescriptor<>("finished", Boolean.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(StageCount value, Context ctx, Collector<String> out) throws Exception {
            Long currentMax = maxStageCount.value();
            if (currentMax == null || value.count > currentMax) {
                maxStageCount.update(value.count);
            }
            registerFinalTimer(ctx);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<String> out) throws Exception {
            finished.update(true);
            registerFinalTimer(ctx);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            if (!Boolean.TRUE.equals(finished.value()) || Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long max = maxStageCount.value();
            out.collect("(" + ctx.getCurrentKey() + "," + (max == null ? 0L : max) + ")");
            emitted.update(true);
        }

        private static void registerFinalTimer(Context ctx) {
            ctx.timerService().registerEventTimeTimer(Long.MAX_VALUE);
        }
    }
}
