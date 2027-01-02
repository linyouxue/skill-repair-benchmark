package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.FilterFunction;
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
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException(
                    "Missing required parameters. Expected: --task_input <path> --job_input <path> --output <path>");
        }

        // Inactivity gap in seconds (default: 10 minutes = 600s).
        final int sesssize = params.getInt("sesssize", 600);
        final long gapMs = sesssize * 1000L;

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskEvents =
                env.addSource(taskSourceOrTest(new GzipTaskEventSource(taskInput)))
                        .assignTimestampsAndWatermarks(
                                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                        .withTimestampAssigner((e, ts) -> e.getTimestampMs()));

        DataStream<JobEvent> jobEvents =
                env.addSource(jobSourceOrTest(new GzipJobEventSource(jobInput)))
                        .assignTimestampsAndWatermarks(
                                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                        .withTimestampAssigner((e, ts) -> e.getTimestampMs()));

        DataStream<TaskEvent> taskSubmits =
                taskEvents.filter(
                        (FilterFunction<TaskEvent>) e -> e.getEventType() == TaskEvent.EVENT_SUBMIT);

        DataStream<JobEvent> terminalJobs =
                jobEvents.filter((FilterFunction<JobEvent>) JobEvent::isTerminal);

        DataStream<Tuple2<Long, Long>> longestStagePerJob =
                taskSubmits
                        .keyBy(TaskEvent::getJobId)
                        .connect(terminalJobs.keyBy(JobEvent::getJobId))
                        .process(new LongestStageWhenJobFinishes(gapMs));

        DataStream<String> formatted = longestStagePerJob.map(new FormatTuple());

        formatted
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>)
                        sinkOrTest(new LocalFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    /** Reads a gzipped CSV file (no header) of task_events. */
    private static final class GzipTaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        private GzipTaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream in =
                            path.endsWith(".gz")
                                    ? new GZIPInputStream(Files.newInputStream(Paths.get(path)))
                                    : Files.newInputStream(Paths.get(path));
                    BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (!line.isEmpty()) {
                        ctx.collect(TaskEvent.fromCsv(line));
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /** Reads a gzipped CSV file (no header) of job_events. */
    private static final class GzipJobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        private GzipJobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream in =
                            path.endsWith(".gz")
                                    ? new GZIPInputStream(Files.newInputStream(Paths.get(path)))
                                    : Files.newInputStream(Paths.get(path));
                    BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = br.readLine()) != null) {
                    if (!line.isEmpty()) {
                        ctx.collect(JobEvent.fromCsv(line));
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    /**
     * Per jobId, tracks stages of task SUBMIT events separated by {@code gapMs} of inactivity.
     * Emits one result once the job reaches a terminal event.
     */
    private static final class LongestStageWhenJobFinishes
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long gapMs;

        private transient ValueState<Long> lastSubmitTsMs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> jobEndTsMs;
        private transient ValueState<Boolean> emitted;

        private LongestStageWhenJobFinishes(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMs =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("lastSubmitTsMs", Long.class));
            currentStageCount =
                    getRuntimeContext()
                            .getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            jobEndTsMs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTsMs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long ts = value.getTimestampMs();

            Long lastTs = lastSubmitTsMs.value();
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
            } else if (ts - lastTs >= gapMs) {
                maxCount = Math.max(maxCount, curCount);
                curCount = 1L;
            } else {
                curCount = curCount + 1L;
            }

            lastSubmitTsMs.update(ts);
            currentStageCount.update(curCount);
            maxStageCount.update(maxCount);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            // Only the first terminal event is used as the job end.
            if (jobEndTsMs.value() != null) {
                return;
            }

            long endTs = value.getTimestampMs();
            jobEndTsMs.update(endTs);
            ctx.timerService().registerEventTimeTimer(endTs);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long endTs = jobEndTsMs.value();
            if (endTs == null || timestamp != endTs) {
                return;
            }

            long curCount = currentStageCount.value() == null ? 0L : currentStageCount.value();
            long maxCount = maxStageCount.value() == null ? 0L : maxStageCount.value();
            long finalMax = Math.max(maxCount, curCount);

            out.collect(Tuple2.of(ctx.getCurrentKey(), finalMax));

            emitted.update(true);
            lastSubmitTsMs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTsMs.clear();
        }
    }

    private static final class FormatTuple implements MapFunction<Tuple2<Long, Long>, String> {
        @Override
        public String map(Tuple2<Long, Long> value) {
            return "(" + value.f0 + "," + value.f1 + ")";
        }
    }

    /** Writes one output record per line to a local file path. */
    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient java.io.BufferedWriter writer;

        private LocalFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path p = Paths.get(path);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer =
                    Files.newBufferedWriter(
                            p,
                            StandardCharsets.UTF_8,
                            StandardOpenOption.CREATE,
                            StandardOpenOption.TRUNCATE_EXISTING,
                            StandardOpenOption.WRITE);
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
