package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.JobEventSource;
import clusterdata.utils.TaskEventSource;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ListState;
import org.apache.flink.api.common.state.ListStateDescriptor;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.common.typeinfo.TypeHint;
import org.apache.flink.api.common.typeinfo.TypeInformation;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.tuple.Tuple3;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.core.fs.FileSystem;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.util.Collector;

import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public class LongestSessionPerJob extends AppBase {

    /**
     * Terminal job lifecycle codes, derived from the Google trace schema.
     * The spec reads "finished" in natural language; all terminal lifecycle
     * transitions must be included (not just FINISH).
     */
    private static final Set<Integer> TERMINAL_JOB_EVENTS = new HashSet<>();
    static {
        TERMINAL_JOB_EVENTS.add(JobEvent.EVICT);
        TERMINAL_JOB_EVENTS.add(JobEvent.FAIL);
        TERMINAL_JOB_EVENTS.add(JobEvent.FINISH);
        TERMINAL_JOB_EVENTS.add(JobEvent.KILL);
        TERMINAL_JOB_EVENTS.add(JobEvent.LOST);
    }

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        System.out.println("output  " + outputPath);
        final int sesssize = params.getInt("sesssize", 600);
        final long gapMicros = (long) sesssize * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> taskEvents = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .setParallelism(1)
                .returns(TaskEvent.class);

        DataStream<JobEvent> jobEvents = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .setParallelism(1)
                .returns(JobEvent.class);

        TypeInformation<Tuple3<Long, Long, Boolean>> tupleType =
                TypeInformation.of(new TypeHint<Tuple3<Long, Long, Boolean>>() {});

        DataStream<Tuple3<Long, Long, Boolean>> submits = taskEvents
                .filter(e -> e.eventType == TaskEvent.SUBMIT)
                .map(e -> Tuple3.of(e.jobId, e.timestamp, Boolean.FALSE))
                .returns(tupleType);

        DataStream<Tuple3<Long, Long, Boolean>> terminals = jobEvents
                .filter(e -> TERMINAL_JOB_EVENTS.contains(e.eventType))
                .map(e -> Tuple3.of(e.jobId, e.timestamp, Boolean.TRUE))
                .returns(tupleType);

        DataStream<Tuple3<Long, Long, Boolean>> unioned = submits.union(terminals)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<Tuple3<Long, Long, Boolean>>forBoundedOutOfOrderness(
                                        Duration.ofSeconds(1))
                                .withTimestampAssigner((event, ts) -> event.f1));

        DataStream<Tuple2<Long, Integer>> results = unioned
                .keyBy(t -> t.f0)
                .process(new StageProcessor(gapMicros))
                .returns(Types.TUPLE(Types.LONG, Types.INT));

        if (out == null) {
            results.writeAsText(outputPath, FileSystem.WriteMode.OVERWRITE).setParallelism(1);
        } else {
            @SuppressWarnings({"rawtypes", "unchecked"})
            org.apache.flink.streaming.api.functions.sink.SinkFunction sink = out;
            results.addSink(sink).setParallelism(1);
        }

        env.execute("LongestSessionPerJob");
    }

    /**
     * Keyed by jobId. Buffers SUBMIT timestamps and a terminal flag until the
     * final event-time watermark. Then, emits (jobId, longestStageSize) only if
     * both a terminal job event AND at least one SUBMIT task event were seen.
     */
    public static class StageProcessor
            extends KeyedProcessFunction<Long, Tuple3<Long, Long, Boolean>, Tuple2<Long, Integer>> {

        private final long gapMicros;

        private transient ListState<Long> submitTimestamps;
        private transient ValueState<Boolean> terminated;
        private transient ValueState<Boolean> timerRegistered;

        public StageProcessor(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            submitTimestamps = getRuntimeContext().getListState(
                    new ListStateDescriptor<>("submits", Types.LONG));
            terminated = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("terminated", Types.BOOLEAN));
            timerRegistered = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("timerRegistered", Types.BOOLEAN));
        }

        @Override
        public void processElement(Tuple3<Long, Long, Boolean> value,
                                   Context ctx,
                                   Collector<Tuple2<Long, Integer>> out) throws Exception {
            Boolean reg = timerRegistered.value();
            if (reg == null || !reg) {
                ctx.timerService().registerEventTimeTimer(Long.MAX_VALUE - 1L);
                timerRegistered.update(Boolean.TRUE);
            }
            if (Boolean.TRUE.equals(value.f2)) {
                terminated.update(Boolean.TRUE);
            } else {
                submitTimestamps.add(value.f1);
            }
        }

        @Override
        public void onTimer(long timestamp,
                            OnTimerContext ctx,
                            Collector<Tuple2<Long, Integer>> out) throws Exception {
            Boolean term = terminated.value();
            // Output eligibility: emit only when both predicates hold.
            if (term == null || !term) {
                return;
            }
            List<Long> ts = new ArrayList<>();
            for (Long t : submitTimestamps.get()) {
                ts.add(t);
            }
            if (ts.isEmpty()) {
                // Job terminated but has no SUBMIT task events; skip.
                return;
            }
            Collections.sort(ts);
            int best = 1;
            int cur = 1;
            for (int i = 1; i < ts.size(); i++) {
                long gap = ts.get(i) - ts.get(i - 1);
                if (gap <= gapMicros) {
                    cur++;
                } else {
                    if (cur > best) best = cur;
                    cur = 1;
                }
            }
            if (cur > best) best = cur;
            out.collect(Tuple2.of(ctx.getCurrentKey(), best));
        }
    }
}
