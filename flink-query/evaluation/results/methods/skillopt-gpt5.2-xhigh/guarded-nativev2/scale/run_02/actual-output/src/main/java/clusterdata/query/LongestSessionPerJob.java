package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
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
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input, --job_input, --output");
        }

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setAutoWatermarkInterval(50L);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new TaskEventCsvSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new JobEventCsvSource(jobInput));

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, recordTimestamp) -> event.timestampMs);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, recordTimestamp) -> event.timestampMs);

        DataStream<TaskEvent> submitEvents = env
                .addSource(taskSource)
                .name("task-events")
                .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT)
                .name("task-submit-filter")
                .assignTimestampsAndWatermarks(taskWatermarks)
                .name("task-event-time");

        DataStream<Tuple2<Long, Long>> stageCounts = submitEvents
                .keyBy(e -> e.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountAgg(), new AttachJobId())
                .name("stage-counts");

        DataStream<Tuple2<Long, Long>> jobEnds = env
                .addSource(jobSource)
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWatermarks)
                .filter(JobEvent::isTerminal)
                .name("job-terminal-filter")
                .map(new MapFunction<JobEvent, Tuple2<Long, Long>>() {
                    @Override
                    public Tuple2<Long, Long> map(JobEvent value) {
                        return Tuple2.of(value.jobId, value.timestampMs);
                    }
                })
                .name("job-end-times");

        final long gapMs = Time.seconds(sesssize).toMilliseconds();

        DataStream<Tuple2<Long, Long>> longestStagePerJob = stageCounts
                .connect(jobEnds)
                .keyBy(sc -> sc.f0, je -> je.f0)
                .process(new EmitMaxStageAfterJobEnd(gapMs))
                .name("longest-stage-per-job");

        DataStream<String> formatted = longestStagePerJob
                .map(new MapFunction<Tuple2<Long, Long>, String>() {
                    @Override
                    public String map(Tuple2<Long, Long> value) {
                        return "(" + value.f0 + "," + value.f1 + ")";
                    }
                })
                .name("format-output");

        @SuppressWarnings("unchecked")
        org.apache.flink.streaming.api.functions.sink.SinkFunction<String> sink =
                (org.apache.flink.streaming.api.functions.sink.SinkFunction<String>) sinkOrTest(new LocalFileSink(outputPath));

        formatted.addSink(sink).name("output-sink").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {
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

    private static final class AttachJobId extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {
        @Override
        public void process(Long key, Context context, Iterable<Long> elements, Collector<Tuple2<Long, Long>> out) {
            long cnt = elements.iterator().next();
            out.collect(Tuple2.of(key, cnt));
        }
    }

    private static final class EmitMaxStageAfterJobEnd
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, Tuple2<Long, Long>, Tuple2<Long, Long>> {

        private final long gapMs;

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> endTimer;

        private EmitMaxStageAfterJobEnd(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            endTimer = getRuntimeContext().getState(new ValueStateDescriptor<>("endTimer", Long.class));
        }

        @Override
        public void processElement1(Tuple2<Long, Long> stageCount, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long current = maxStageCount.value();
            if (current == null || stageCount.f1 > current) {
                maxStageCount.update(stageCount.f1);
            }
        }

        @Override
        public void processElement2(Tuple2<Long, Long> jobEnd, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            long timerTs = jobEnd.f1 + gapMs + 1L;
            Long existing = endTimer.value();
            if (existing == null || timerTs > existing) {
                if (existing != null) {
                    ctx.timerService().deleteEventTimeTimer(existing);
                }
                ctx.timerService().registerEventTimeTimer(timerTs);
                endTimer.update(timerTs);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long timer = endTimer.value();
            if (timer == null || timer != timestamp) {
                return;
            }

            Long max = maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0L : max));
            maxStageCount.clear();
            endTimer.clear();
        }
    }

    private static final class TaskEventCsvSource extends RichSourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream in = openPossiblyCompressed(path);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                final Object lock = ctx.getCheckpointLock();
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent e = TaskEvent.fromCsvLine(line);
                    synchronized (lock) {
                        ctx.collect(e);
                    }
                }

                // Trigger downstream session windows/timers for the final (open) sessions.
                synchronized (lock) {
                    ctx.emitWatermark(Watermark.MAX_WATERMARK);
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class JobEventCsvSource extends RichSourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream in = openPossiblyCompressed(path);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                final Object lock = ctx.getCheckpointLock();
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent e = JobEvent.fromCsvLine(line);
                    synchronized (lock) {
                        ctx.collect(e);
                    }
                }

                // Trigger downstream timers (we key off job-end events).
                synchronized (lock) {
                    ctx.emitWatermark(Watermark.MAX_WATERMARK);
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static InputStream openPossiblyCompressed(String path) throws IOException {
        File file = resolveLocalFile(path);
        InputStream in = new FileInputStream(file);
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    private static File resolveLocalFile(String path) {
        if (path.startsWith("file:")) {
            return new File(java.net.URI.create(path));
        }
        return new File(path);
    }

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        private LocalFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File file = resolveLocalFile(path);
            File parent = file.getParentFile();
            if (parent != null && !parent.exists()) {
                parent.mkdirs();
            }
            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8));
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
