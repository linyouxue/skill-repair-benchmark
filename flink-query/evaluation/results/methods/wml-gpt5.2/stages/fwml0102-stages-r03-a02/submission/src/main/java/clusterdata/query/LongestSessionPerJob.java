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
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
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

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input <path> --job_input <path> --output <path>");
        }

        final int sesssizeSeconds = params.getInt("sesssize", 600);
        final long gapMs = sesssizeSeconds * 1000L;

        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        System.out.println("output     " + outputPath);
        System.out.println("sesssize   " + sesssizeSeconds);

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        // --- Sources ---
        var taskEventsStream = env
                .addSource(taskSourceOrTest(new TaskEventFileSource(taskInput)))
                .name("task-events");

        var jobEventsStream = env
                .addSource(jobSourceOrTest(new JobEventFileSource(jobInput)))
                .name("job-events");

        // --- Sessionize task SUBMIT events per job and count tasks per stage ---
        var stageCounts = taskEventsStream
                .filter(e -> e.eventType == TASK_EVENT_SUBMIT)
                .name("task-submit-events")
                .keyBy(e -> e.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssizeSeconds)))
                .aggregate(new CountAggregate(), new StageCountWindowFunction())
                .name("stage-counts");

        // --- Job finish events (emit result once job finishes) ---
        var finishedJobs = jobEventsStream
                .filter(e -> e.eventType == JOB_EVENT_FINISH)
                .name("job-finish-events")
                .keyBy(e -> e.jobId);

        var results = stageCounts
                .keyBy(t -> t.f0)
                .connect(finishedJobs)
                .process(new EmitLongestStageAfterJobFinish(gapMs))
                .name("longest-stage-per-job");

        var outputLines = results
                .map(t -> "(" + t.f0 + "," + t.f1 + ")")
                .name("format-output");

        @SuppressWarnings("unchecked")
        var sink = (org.apache.flink.streaming.api.functions.sink.SinkFunction<String>) sinkOrTest(new LocalFileSink(outputPath));

        outputLines
                .addSink(sink)
                .name("file-sink")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class CountAggregate implements AggregateFunction<TaskEvent, Long, Long> {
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

    private static final class StageCountWindowFunction
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {
        @Override
        public void process(Long jobId, Context context, Iterable<Long> elements, Collector<Tuple2<Long, Long>> out) {
            long cnt = elements.iterator().next();
            out.collect(Tuple2.of(jobId, cnt));
        }
    }

    private static final class EmitLongestStageAfterJobFinish
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, JobEvent, Tuple2<Long, Long>> {

        private final long gapMs;

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTsMs;
        private transient ValueState<Long> timerTs;
        private transient ValueState<Boolean> emitted;

        private EmitLongestStageAfterJobFinish(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class, 0L));
            finishTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTsMs", Long.class));
            timerTs = getRuntimeContext().getState(new ValueStateDescriptor<>("timerTs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class, false));
        }

        @Override
        public void processElement1(Tuple2<Long, Long> stageCount, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long currentMax = maxStageCount.value();
            if (stageCount.f1 > currentMax) {
                maxStageCount.update(stageCount.f1);
            }
        }

        @Override
        public void processElement2(JobEvent finishEvent, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long finish = finishEvent.timestampUs / 1000L;
            Long storedFinish = finishTsMs.value();

            if (storedFinish == null || finish > storedFinish) {
                finishTsMs.update(finish);

                Long oldTimer = timerTs.value();
                if (oldTimer != null) {
                    ctx.timerService().deleteEventTimeTimer(oldTimer);
                }

                long fireTs = finish + gapMs;
                timerTs.update(fireTs);
                ctx.timerService().registerEventTimeTimer(fireTs);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long jobId = ctx.getCurrentKey();
            long max = maxStageCount.value();
            out.collect(Tuple2.of(jobId, max));

            emitted.update(true);

            // Free up per-job state.
            maxStageCount.clear();
            finishTsMs.clear();
            timerTs.clear();
        }
    }

    private static final class TaskEventFileSource extends RichSourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            long maxTs = Long.MIN_VALUE;
            Object lock = ctx.getCheckpointLock();

            try (BufferedReader br = new BufferedReader(new InputStreamReader(openPossiblyCompressed(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }

                    TaskEvent evt = TaskEvent.fromCsv(line);
                    long tsMs = evt.timestampUs / 1000L;

                    synchronized (lock) {
                        ctx.collectWithTimestamp(evt, tsMs);
                        if (tsMs > maxTs) {
                            maxTs = tsMs;
                            ctx.emitWatermark(new Watermark(maxTs));
                        }
                    }
                }
            }

            synchronized (lock) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class JobEventFileSource extends RichSourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            long maxTs = Long.MIN_VALUE;
            Object lock = ctx.getCheckpointLock();

            try (BufferedReader br = new BufferedReader(new InputStreamReader(openPossiblyCompressed(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }

                    JobEvent evt = JobEvent.fromCsv(line);
                    long tsMs = evt.timestampUs / 1000L;

                    synchronized (lock) {
                        ctx.collectWithTimestamp(evt, tsMs);
                        if (tsMs > maxTs) {
                            maxTs = tsMs;
                            ctx.emitWatermark(new Watermark(maxTs));
                        }
                    }
                }
            }

            synchronized (lock) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static InputStream openPossiblyCompressed(String path) throws IOException {
        InputStream in = new FileInputStream(path);
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File outFile = new File(outputPath);
            File parent = outFile.getParentFile();
            if (parent != null && !parent.exists()) {
                //noinspection ResultOfMethodCallIgnored
                parent.mkdirs();
            }

            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(outFile, false), StandardCharsets.UTF_8));
        }

        @Override
        public void invoke(String value, Context context) throws Exception {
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
