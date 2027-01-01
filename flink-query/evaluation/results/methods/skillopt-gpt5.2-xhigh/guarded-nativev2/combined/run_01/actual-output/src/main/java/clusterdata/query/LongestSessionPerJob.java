package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.sinks.LocalTextFileSink;
import clusterdata.sources.JobEventSource;
import clusterdata.sources.TaskEventSource;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.SerializableTimestampAssigner;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.KeyedStream;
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
        final int sesssizeSeconds = params.getInt("sesssize", 600);
        final long sessionGapMillis = sesssizeSeconds * 1_000L;

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setGlobalJobParameters(params);

        WatermarkStrategy<TaskEvent> taskWms = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((SerializableTimestampAssigner<TaskEvent>) (e, ts) -> e.getEventTimeMillis());

        WatermarkStrategy<JobEvent> jobWms = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((SerializableTimestampAssigner<JobEvent>) (e, ts) -> e.getEventTimeMillis());

        DataStream<TaskEvent> taskEventsStream = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWms);

        DataStream<JobEvent> jobEventsStream = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWms);

        KeyedStream<TaskEvent, Long> submitsByJob = taskEventsStream
                .filter(TaskEvent::isSubmit)
                .name("task-submits")
                .keyBy(TaskEvent::getJobId);

        KeyedStream<JobEvent, Long> terminalJobsByJob = jobEventsStream
                .filter(JobEvent::isTerminal)
                .name("job-terminal")
                .keyBy(JobEvent::getJobId);

        DataStream<Tuple2<Long, Integer>> longestStageByJob = submitsByJob
                .connect(terminalJobsByJob)
                .process(new LongestStageOnJobFinish(sessionGapMillis))
                .name("longest-stage-per-job");

        DataStream<String> formatted = longestStageByJob
                .map(t -> "(" + t.f0 + "," + t.f1 + ")")
                .name("format-output");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath));

        formatted
                .addSink(sink)
                .name("local-file-sink")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /**
     * Tracks per-job session stages based on SUBMIT events and emits the maximum
     * stage size once a terminal job event has been observed.
     */
    public static class LongestStageOnJobFinish
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long sessionGapMillis;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> jobEndTs;
        private transient ValueState<Boolean> done;

        public LongestStageOnJobFinish(long sessionGapMillis) {
            this.sessionGapMillis = sessionGapMillis;
        }

        @Override
        public void open(org.apache.flink.configuration.Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            jobEndTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTs", Long.class));
            done = getRuntimeContext().getState(new ValueStateDescriptor<>("done", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent event, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (Boolean.TRUE.equals(done.value())) {
                return;
            }

            Long endTs = jobEndTs.value();
            long ts = event.getEventTimeMillis();
            if (endTs != null && ts > endTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Integer current = currentStageCount.value();
            Integer max = maxStageCount.value();
            if (max == null) {
                max = 0;
            }

            if (lastTs == null || current == null) {
                current = 1;
            } else if (ts - lastTs < sessionGapMillis) {
                current = current + 1;
            } else {
                max = Math.max(max, current);
                current = 1;
            }

            lastSubmitTs.update(ts);
            currentStageCount.update(current);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (Boolean.TRUE.equals(done.value())) {
                return;
            }

            long ts = event.getEventTimeMillis();
            Long existing = jobEndTs.value();
            if (existing == null || ts < existing) {
                jobEndTs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (Boolean.TRUE.equals(done.value())) {
                return;
            }

            Long endTs = jobEndTs.value();
            if (endTs == null || timestamp != endTs) {
                return;
            }

            Integer max = maxStageCount.value();
            if (max == null) {
                max = 0;
            }

            Integer current = currentStageCount.value();
            if (current != null) {
                max = Math.max(max, current);
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            done.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTs.clear();
        }
    }
}
