package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.JobEventGzSource;
import clusterdata.utils.TaskEventGzSource;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.FilterFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.common.typeinfo.TypeHint;
import org.apache.flink.api.common.typeinfo.TypeInformation;
import org.apache.flink.api.java.functions.KeySelector;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.core.fs.FileSystem;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.KeyedStream;
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

/**
 * For every job, identifies the longest "stage" - a run of task SUBMIT events
 * separated from each other by at most {@code sesssize} seconds in event time -
 * and emits the number of tasks in that longest stage once the job FINISH event
 * is observed.
 *
 * <p>Output tuples are of the form {@code (jobId, longestStageTaskCount)}.
 */
public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);

        final int sessSizeSeconds = params.getInt("sesssize", 600);
        final long sessionGapMicros = sessSizeSeconds * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new TaskEventGzSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new JobEventGzSource(jobInput));

        // Timestamps are assigned by the source via collectWithTimestamp;
        // the trace files are already time-ordered, so an ascending watermark
        // strategy is sufficient.
        DataStream<TaskEvent> taskEvents = env
                .addSource(taskSource)
                .returns(TypeInformation.of(TaskEvent.class))
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.time));

        DataStream<JobEvent> jobEvents = env
                .addSource(jobSource)
                .returns(TypeInformation.of(JobEvent.class))
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.time));

        DataStream<TaskEvent> submits = taskEvents.filter(new FilterFunction<TaskEvent>() {
            @Override
            public boolean filter(TaskEvent e) {
                return e.eventType == TaskEvent.SUBMIT;
            }
        });

        DataStream<JobEvent> finishes = jobEvents.filter(new FilterFunction<JobEvent>() {
            @Override
            public boolean filter(JobEvent e) {
                return e.eventType == JobEvent.FINISH;
            }
        });

        KeyedStream<TaskEvent, Long> keyedSubmits = submits.keyBy(
                (KeySelector<TaskEvent, Long>) e -> e.jobId,
                TypeInformation.of(Long.class));
        KeyedStream<JobEvent, Long> keyedFinishes = finishes.keyBy(
                (KeySelector<JobEvent, Long>) e -> e.jobId,
                TypeInformation.of(Long.class));

        SingleOutputStreamOperator<Tuple2<Long, Integer>> results = keyedSubmits
                .connect(keyedFinishes)
                .process(new SessionTrackingFunction(sessionGapMicros))
                .returns(new TypeHint<Tuple2<Long, Integer>>() {});

        if (out != null) {
            @SuppressWarnings({"rawtypes", "unchecked"})
            SinkFunction<Tuple2<Long, Integer>> sink = (SinkFunction) out;
            results.addSink(sink);
        } else {
            results.writeAsText(outputPath, FileSystem.WriteMode.OVERWRITE).setParallelism(1);
        }

        env.execute("LongestSessionPerJob");
    }

    /**
     * Keyed by jobId. For every SUBMIT event, extends the current stage or
     * starts a new one when the time gap from the last SUBMIT exceeds
     * {@code sessionGapMicros}. When the matching job FINISH event arrives,
     * registers an event-time timer so that all prior SUBMIT events are
     * processed before emitting the result.
     */
    public static class SessionTrackingFunction
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long sessionGapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> finishTime;

        public SessionTrackingFunction(long sessionGapMicros) {
            this.sessionGapMicros = sessionGapMicros;
        }

        @Override
        public void open(org.apache.flink.configuration.Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("maxStageCount", Integer.class));
            finishTime = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("finishTime", Long.class));
        }

        @Override
        public void processElement1(TaskEvent task, Context ctx,
                                    Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long lastTs = lastSubmitTs.value();
            Integer curr = currentStageCount.value();
            Integer max = maxStageCount.value();
            if (max == null) max = 0;

            if (lastTs == null || task.time - lastTs > sessionGapMicros) {
                if (curr != null && curr > max) {
                    max = curr;
                }
                curr = 1;
            } else {
                curr = (curr == null ? 1 : curr + 1);
            }

            lastSubmitTs.update(task.time);
            currentStageCount.update(curr);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent job, Context ctx,
                                    Collector<Tuple2<Long, Integer>> out) throws Exception {
            // Defer emission until the watermark has passed the FINISH time to
            // guarantee that every SUBMIT event up to that point is applied.
            finishTime.update(job.time);
            ctx.timerService().registerEventTimeTimer(job.time);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx,
                            Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long ft = finishTime.value();
            if (ft == null || timestamp != ft) {
                return;
            }

            Integer curr = currentStageCount.value();
            Integer max = maxStageCount.value();
            if (max == null) max = 0;
            if (curr != null && curr > max) {
                max = curr;
            }

            if (max > 0) {
                out.collect(Tuple2.of(ctx.getCurrentKey(), max));
            }

            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTime.clear();
        }
    }
}
