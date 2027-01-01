package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.streaming.api.watermark.Watermark;

import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final int TASK_EVENT_SUBMIT = 0;
    private static final int JOB_EVENT_FINISH = 4;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        var taskStream =
                env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                        .name("task-events");

        var jobStream =
                env.addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                        .name("job-events");

        var stageCounts =
                taskStream.filter(e -> e.eventType == TASK_EVENT_SUBMIT)
                        .keyBy(e -> e.jobId)
                        .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                        .aggregate(new CountAgg(), new StageCountWindowFunction());

        var finishedJobs = jobStream.filter(e -> e.eventType == JOB_EVENT_FINISH);

        var result =
                stageCounts.keyBy(sc -> sc.f0)
                        .connect(finishedJobs.keyBy(e -> e.jobId))
                        .process(new EmitLongestStageOnFinish(sesssize));

        var formatted = result.map(t -> "(" + t.f0 + "," + t.f1 + ")");

        formatted.addSink((SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {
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

    private static class StageCountWindowFunction
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {

        @Override
        public void process(
                Long jobId,
                Context context,
                Iterable<Long> elements,
                Collector<Tuple2<Long, Long>> out) {
            long count = elements.iterator().next();
            out.collect(Tuple2.of(jobId, count));
        }
    }

    private static class EmitLongestStageOnFinish
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, JobEvent, Tuple2<Long, Long>> {

        private final long gapMs;

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTimerTs;

        private EmitLongestStageOnFinish(int gapSeconds) {
            this.gapMs = gapSeconds * 1000L;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTimerTs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("finishTimerTs", Long.class));
        }

        @Override
        public void processElement1(
                Tuple2<Long, Long> stageCount,
                Context ctx,
                Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long currentMax = maxStageCount.value();
            long nextMax = currentMax == null ? stageCount.f1 : Math.max(currentMax, stageCount.f1);
            maxStageCount.update(nextMax);
        }

        @Override
        public void processElement2(JobEvent finish, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (finishTimerTs.value() != null) {
                return;
            }
            long timerTs = finish.timestamp + gapMs;
            finishTimerTs.update(timerTs);
            ctx.timerService().registerEventTimeTimer(timerTs);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long registered = finishTimerTs.value();
            if (registered == null || registered != timestamp) {
                return;
            }

            Long max = maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0L : max));

            maxStageCount.clear();
            finishTimerTs.clear();
        }
    }

    private static class TaskEventSource extends RichSourceFunction<TaskEvent> {

        private final String path;
        private transient boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceFunction.SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                return;
            }

            try (BufferedReader reader = openReader(path)) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, event.timestamp);
                    }
                }
            }

            synchronized (ctx.getCheckpointLock()) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static class JobEventSource extends RichSourceFunction<JobEvent> {

        private final String path;
        private transient boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceFunction.SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                return;
            }

            try (BufferedReader reader = openReader(path)) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsvLine(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, event.timestamp);
                    }
                }
            }

            synchronized (ctx.getCheckpointLock()) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static BufferedReader openReader(String path) throws Exception {
        InputStream in = new FileInputStream(path);
        if (path.endsWith(".gz")) {
            in = new GZIPInputStream(in);
        }
        return new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
    }

    private static class LocalTextFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (path == null) {
                return;
            }

            File file = new File(path);
            File parent = file.getParentFile();
            if (parent != null && !parent.exists()) {
                parent.mkdirs();
            }

            writer = new BufferedWriter(new FileWriter(file, false));
        }

        @Override
        public void invoke(String value, SinkFunction.Context context) throws Exception {
            if (writer == null) {
                return;
            }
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
}
