package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.core.fs.FSDataInputStream;
import org.apache.flink.core.fs.FSDataOutputStream;
import org.apache.flink.core.fs.FileSystem;
import org.apache.flink.core.fs.Path;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long MICROS_IN_SECOND = 1_000_000L;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);
        final long gapMicros = sesssize * MICROS_IN_SECOND;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        var taskStream = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .name("task-events")
                .setParallelism(1)
                .filter(TaskEvent::isSubmit)
                .name("task-submits");

        var jobStream = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .name("job-events")
                .setParallelism(1)
                .filter(JobEvent::isTerminal)
                .name("job-terminal-events");

        var results = taskStream
                .connect(jobStream)
                .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                .process(new LongestStagePerJobProcessFunction(gapMicros))
                .name("longest-stage-per-job");

        results
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>) sinkOrTest(new SingleFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class TaskEventSource extends RichSourceFunction<TaskEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private TaskEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (inputPath == null) {
                return;
            }

            Path path = new Path(inputPath);
            FileSystem fs = path.getFileSystem();

            try (FSDataInputStream fsIn = fs.open(path);
                 InputStream in = wrapGzipIfNeeded(fsIn, inputPath);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                long lastWatermark = Long.MIN_VALUE;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsv(line);
                    if (event == null) {
                        continue;
                    }

                    long ts = event.getTimestampMicros();
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, ts);
                        if (ts > lastWatermark) {
                            lastWatermark = ts;
                            ctx.emitWatermark(new Watermark(ts - 1));
                        }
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

    private static final class JobEventSource extends RichSourceFunction<JobEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private JobEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (inputPath == null) {
                return;
            }

            Path path = new Path(inputPath);
            FileSystem fs = path.getFileSystem();

            try (FSDataInputStream fsIn = fs.open(path);
                 InputStream in = wrapGzipIfNeeded(fsIn, inputPath);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                long lastWatermark = Long.MIN_VALUE;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsv(line);
                    if (event == null) {
                        continue;
                    }

                    long ts = event.getTimestampMicros();
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, ts);
                        if (ts > lastWatermark) {
                            lastWatermark = ts;
                            ctx.emitWatermark(new Watermark(ts - 1));
                        }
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

    private static InputStream wrapGzipIfNeeded(InputStream inputStream, String path) throws Exception {
        if (path != null && path.endsWith(".gz")) {
            return new GZIPInputStream(inputStream);
        }
        return inputStream;
    }

    private static final class LongestStagePerJobProcessFunction extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> jobEndTs;

        private LongestStagePerJobProcessFunction(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            jobEndTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTs", Long.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<String> out) throws Exception {
            Long endTs = jobEndTs.value();
            long ts = value.getTimestampMicros();
            if (endTs != null && ts > endTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Integer curCount = currentStageCount.value();
            Integer maxCount = maxStageCount.value();

            if (lastTs == null || ts - lastTs > gapMicros) {
                if (curCount != null) {
                    maxCount = max(maxCount, curCount);
                }
                curCount = 1;
            } else {
                curCount = curCount == null ? 1 : (curCount + 1);
            }

            lastSubmitTs.update(ts);
            currentStageCount.update(curCount);
            maxStageCount.update(maxCount);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<String> out) throws Exception {
            if (!value.isTerminal()) {
                return;
            }

            if (jobEndTs.value() != null) {
                return;
            }

            long endTs = value.getTimestampMicros();
            jobEndTs.update(endTs);
            ctx.timerService().registerEventTimeTimer(endTs);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Integer maxCount = maxStageCount.value();
            Integer curCount = currentStageCount.value();
            int longest = max(maxCount, curCount);

            out.collect("(" + ctx.getCurrentKey() + "," + longest + ")");

            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTs.clear();
        }

        private static int max(Integer a, Integer b) {
            int ai = a == null ? 0 : a;
            int bi = b == null ? 0 : b;
            return Math.max(ai, bi);
        }
    }

    private static final class SingleFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private SingleFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                return;
            }

            Path path = new Path(outputPath);
            FileSystem fs = path.getFileSystem();
            FSDataOutputStream out = fs.create(path, FileSystem.WriteMode.OVERWRITE);
            writer = new BufferedWriter(new OutputStreamWriter(out, StandardCharsets.UTF_8));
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
}
