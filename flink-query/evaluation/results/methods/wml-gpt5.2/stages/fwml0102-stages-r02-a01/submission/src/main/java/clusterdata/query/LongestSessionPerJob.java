package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.KeyedStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: --task_input");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: --job_input");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("Missing required parameter: --output");
        }

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setGlobalJobParameters(params);

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forBoundedOutOfOrderness(Duration.ZERO)
                .withTimestampAssigner((e, ts) -> e.timestamp);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forBoundedOutOfOrderness(Duration.ZERO)
                .withTimestampAssigner((e, ts) -> e.timestamp);

        DataStream<TaskEvent> taskEventsStream = env
                .addSource(taskSourceOrTest(new GzipTaskEventSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> jobEventsStream = env
                .addSource(jobSourceOrTest(new GzipJobEventSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWatermarks);

        KeyedStream<TaskEvent, Long> taskSubmits = taskEventsStream
                .filter(e -> e.eventType == TaskEvent.EVENT_SUBMIT)
                .name("task-submit")
                .keyBy(e -> e.jobId);

        KeyedStream<JobEvent, Long> jobTerminalEvents = jobEventsStream
                .filter(JobEvent::isTerminal)
                .name("job-terminal")
                .keyBy(e -> e.jobId);

        DataStream<Tuple2<Long, Integer>> result = taskSubmits
                .connect(jobTerminalEvents)
                .process(new LongestStagePerFinishedJob(sesssize))
                .name("longest-stage-per-job");

        @SuppressWarnings("unchecked")
        SinkFunction<Tuple2<Long, Integer>> testSink =
                (SinkFunction<Tuple2<Long, Integer>>) sinkOrTest(new NoOpSink<>());

        result
                .addSink(testSink)
                .name("test-sink");

        if (outputPath != null) {
            result
                    .map(Tuple2::toString)
                    .name("format-output")
                    .addSink(new LocalTextFileSink(outputPath))
                    .name("write-output")
                    .setParallelism(1);
        }

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerFinishedJob
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long sessionGapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> jobEndTs;

        private LongestStagePerFinishedJob(int sessionGapSeconds) {
            this.sessionGapMicros = sessionGapSeconds * 1_000_000L;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "lastSubmitTs",
                    Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "currentStageCount",
                    Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "maxStageCount",
                    Integer.class));
            jobEndTs = getRuntimeContext().getState(new ValueStateDescriptor<>(
                    "jobEndTs",
                    Long.class));
        }

        @Override
        public void processElement1(TaskEvent task, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            Long endTs = jobEndTs.value();
            if (endTs != null && task.timestamp > endTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Integer cur = currentStageCount.value();
            Integer max = maxStageCount.value();
            if (max == null) {
                max = 0;
            }

            if (lastTs == null) {
                cur = 1;
            } else if (task.timestamp - lastTs > sessionGapMicros) {
                if (cur != null && cur > max) {
                    max = cur;
                }
                cur = 1;
            } else {
                cur = (cur == null ? 0 : cur) + 1;
            }

            lastSubmitTs.update(task.timestamp);
            currentStageCount.update(cur);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent job, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            long ts = job.timestamp;
            Long existing = jobEndTs.value();
            if (existing == null || ts > existing) {
                jobEndTs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            Long endTs = jobEndTs.value();
            if (endTs == null || timestamp != endTs) {
                return;
            }

            Integer cur = currentStageCount.value();
            Integer max = maxStageCount.value();
            int maxVal = max == null ? 0 : max;
            if (cur != null && cur > maxVal) {
                maxVal = cur;
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), maxVal));

            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTs.clear();
        }
    }

    private static final class GzipTaskEventSource implements SourceFunction<TaskEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private GzipTaskEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (inputPath == null) {
                return;
            }

            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    new GZIPInputStream(Files.newInputStream(Path.of(inputPath))),
                    StandardCharsets.UTF_8))) {
                final Object lock = ctx.getCheckpointLock();
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsvLine(line);
                    synchronized (lock) {
                        ctx.collect(event);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class GzipJobEventSource implements SourceFunction<JobEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private GzipJobEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (inputPath == null) {
                return;
            }

            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    new GZIPInputStream(Files.newInputStream(Path.of(inputPath))),
                    StandardCharsets.UTF_8))) {
                final Object lock = ctx.getCheckpointLock();
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsvLine(line);
                    synchronized (lock) {
                        ctx.collect(event);
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class LocalTextFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                return;
            }

            Path out = Path.of(outputPath);
            Path parent = out.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(outputPath, false), StandardCharsets.UTF_8));
        }

        @Override
        public void invoke(String value, Context context) throws Exception {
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


    private static final class NoOpSink<T> implements SinkFunction<T> {
        @Override
        public void invoke(T value, Context context) {
        }
    }

}
