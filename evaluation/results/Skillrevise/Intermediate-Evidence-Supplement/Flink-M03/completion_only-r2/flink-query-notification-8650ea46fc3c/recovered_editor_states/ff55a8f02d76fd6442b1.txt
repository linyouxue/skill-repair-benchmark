package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;

import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.FilterFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.functions.KeySelector;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.core.fs.FileSystem;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long INACTIVITY_GAP_MICROS = 10L * 60L * 1_000_000L;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new GzipTaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new GzipJobEventSource(jobInput));

        WatermarkStrategy<TaskEvent> taskWm = WatermarkStrategy
                .<TaskEvent>forBoundedOutOfOrderness(Duration.ZERO)
                .withTimestampAssigner((e, ts) -> e.timestamp);

        WatermarkStrategy<JobEvent> jobWm = WatermarkStrategy
                .<JobEvent>forBoundedOutOfOrderness(Duration.ZERO)
                .withTimestampAssigner((e, ts) -> e.timestamp);

        DataStream<TaskEvent> taskSubmits = env
                .addSource(taskSource)
                .returns(TaskEvent.class)
                .filter(new FilterFunction<TaskEvent>() {
                    @Override
                    public boolean filter(TaskEvent value) {
                        return value.eventType == TaskEvent.SUBMIT;
                    }
                })
                .assignTimestampsAndWatermarks(taskWm);

        DataStream<JobEvent> jobFinishes = env
                .addSource(jobSource)
                .returns(JobEvent.class)
                .filter(new FilterFunction<JobEvent>() {
                    @Override
                    public boolean filter(JobEvent value) {
                        return value.eventType == JobEvent.FINISH;
                    }
                })
                .assignTimestampsAndWatermarks(jobWm);

        DataStream<Tuple2<Long, Long>> result = taskSubmits
                .keyBy((KeySelector<TaskEvent, Long>) t -> t.jobId)
                .connect(jobFinishes.keyBy((KeySelector<JobEvent, Long>) j -> j.jobId))
                .process(new LongestStageProcessFunction());

        DataStream<String> formatted = result.map(t -> "(" + t.f0 + "," + t.f1 + ")");

        if (out != null) {
            formatted.addSink(out).setParallelism(1);
        } else {
            formatted.writeAsText(outputPath, FileSystem.WriteMode.OVERWRITE).setParallelism(1);
        }

        env.execute("LongestSessionPerJob");
    }

    public static class LongestStageProcessFunction
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> currentStageLastTs;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTimestamp;

        @Override
        public void open(Configuration parameters) {
            currentStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("currentStageCount", Long.class));
            currentStageLastTs = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("currentStageLastTs", Long.class));
            maxStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTimestamp = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("finishTimestamp", Long.class));
        }

        @Override
        public void processElement1(TaskEvent task, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long lastTs = currentStageLastTs.value();
            Long curCount = currentStageCount.value();
            Long maxCount = maxStageCount.value();
            if (maxCount == null) maxCount = 0L;

            if (lastTs == null || curCount == null) {
                curCount = 1L;
            } else if (task.timestamp - lastTs > INACTIVITY_GAP_MICROS) {
                if (curCount > maxCount) maxCount = curCount;
                curCount = 1L;
            } else {
                curCount = curCount + 1L;
            }

            if (curCount > maxCount) maxCount = curCount;

            currentStageCount.update(curCount);
            currentStageLastTs.update(task.timestamp);
            maxStageCount.update(maxCount);
        }

        @Override
        public void processElement2(JobEvent job, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            finishTimestamp.update(job.timestamp);
            ctx.timerService().registerEventTimeTimer(job.timestamp);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long finish = finishTimestamp.value();
            if (finish == null || timestamp != finish) {
                return;
            }
            Long maxCount = maxStageCount.value();
            if (maxCount == null) maxCount = 0L;
            Long curCount = currentStageCount.value();
            if (curCount != null && curCount > maxCount) maxCount = curCount;

            out.collect(Tuple2.of(ctx.getCurrentKey(), maxCount));

            currentStageCount.clear();
            currentStageLastTs.clear();
            maxStageCount.clear();
            finishTimestamp.clear();
        }
    }

    public static class GzipTaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public GzipTaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader r = new BufferedReader(new InputStreamReader(
                    new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = r.readLine()) != null) {
                    if (line.isEmpty()) continue;
                    TaskEvent e = TaskEvent.fromCsv(line);
                    ctx.collectWithTimestamp(e, e.timestamp);
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    public static class GzipJobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public GzipJobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader r = new BufferedReader(new InputStreamReader(
                    new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = r.readLine()) != null) {
                    if (line.isEmpty()) continue;
                    JobEvent e = JobEvent.fromCsv(line);
                    ctx.collectWithTimestamp(e, e.timestamp);
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }
}
