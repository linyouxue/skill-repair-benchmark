package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.RuntimeExecutionMode;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final int EVENT_SUBMIT = 0;

    private static boolean isTerminalJobEvent(int eventType) {
        // Google cluster traces: 3=FAIL, 4=FINISH, 5=KILL, 6=LOST.
        return eventType == 3 || eventType == 4 || eventType == 5 || eventType == 6;
    }

    private static InputStream openMaybeGzip(String path) throws IOException {
        InputStream raw = Files.newInputStream(Paths.get(path));
        return path.endsWith(".gz") ? new GZIPInputStream(raw) : raw;
    }

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Missing required parameters: task_input, job_input, output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setRuntimeMode(RuntimeExecutionMode.BATCH);

        DataStream<TaskEvent> taskEvents = env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .name("task-events");

        WatermarkStrategy<TaskEvent> taskWms = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.getTimestampMillis());

        DataStream<TaskEvent> taskSubmits = taskEvents
                .assignTimestampsAndWatermarks(taskWms)
                .filter(e -> e.getEventType() == EVENT_SUBMIT)
                .name("task-submits");

        DataStream<JobEvent> jobEvents = env.addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .name("job-events");

        WatermarkStrategy<JobEvent> jobWms = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.getTimestampMillis());

        DataStream<Long> finishedJobs = jobEvents
                .assignTimestampsAndWatermarks(jobWms)
                .filter(e -> isTerminalJobEvent(e.getEventType()))
                .map(JobEvent::getJobId)
                .name("finished-jobs");

        DataStream<String> resultLines = taskSubmits
                .connect(finishedJobs)
                .keyBy(TaskEvent::getJobId, id -> id)
                .process(new LongestStagePerJob(sesssize))
                .name("longest-stage-per-job");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath));

        resultLines.addSink(sink).name("output").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class TaskEventSource extends RichSourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream in = openMaybeGzip(path);
                 BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsv(line);
                    if (event == null) {
                        continue;
                    }
                    synchronized (ctx.getCheckpointLock()) {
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

    private static class JobEventSource extends RichSourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream in = openMaybeGzip(path);
                 BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsv(line);
                    if (event == null) {
                        continue;
                    }
                    synchronized (ctx.getCheckpointLock()) {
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

    private static class LongestStagePerJob extends KeyedCoProcessFunction<Long, TaskEvent, Long, String> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitMicros;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Boolean> finished;

        private LongestStagePerJob(int gapSeconds) {
            this.gapMicros = gapSeconds * 1_000_000L;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitMicros = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("lastSubmitMicros", Long.class));
            currentStageCount = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finished = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("finished", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<String> out) throws Exception {
            long ts = value.getTimestampMicros();

            Long last = lastSubmitMicros.value();
            Long current = currentStageCount.value();
            Long max = maxStageCount.value();
            if (max == null) {
                max = 0L;
            }

            if (last == null) {
                current = 1L;
            } else if (ts - last >= gapMicros) {
                if (current != null && current > max) {
                    max = current;
                }
                current = 1L;
            } else {
                current = (current == null ? 0L : current) + 1L;
            }

            lastSubmitMicros.update(ts);
            currentStageCount.update(current);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(Long value, Context ctx, Collector<String> out) throws Exception {
            finished.update(true);
            ctx.timerService().registerEventTimeTimer(Long.MAX_VALUE);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Boolean isFinished = finished.value();
            if (isFinished == null || !isFinished) {
                return;
            }

            long max = maxStageCount.value() == null ? 0L : maxStageCount.value();
            long current = currentStageCount.value() == null ? 0L : currentStageCount.value();
            long longest = Math.max(max, current);

            out.collect("(" + ctx.getCurrentKey() + "," + longest + ")");

            lastSubmitMicros.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finished.clear();
        }
    }

    private static class LocalTextFileSink extends RichSinkFunction<String> {
        private final String outputPath;
        private transient java.io.BufferedWriter writer;

        private LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path p = Paths.get(outputPath);
            Path parent = p.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer = Files.newBufferedWriter(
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
