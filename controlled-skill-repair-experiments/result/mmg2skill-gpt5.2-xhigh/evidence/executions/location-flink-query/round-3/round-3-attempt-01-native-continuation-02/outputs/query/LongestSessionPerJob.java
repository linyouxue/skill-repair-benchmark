package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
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
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.Serializable;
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
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);
        final long gapMs = sesssize * 1000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> tasks = env.addSource(taskSourceOrTest(new TaskEventFileSource(taskInput)))
                .name("task-events");

        DataStream<JobEvent> jobs = env.addSource(jobSourceOrTest(new JobEventFileSource(jobInput)))
                .name("job-events");

        DataStream<TaskEvent> taskSubmits = tasks.filter((FilterFunction<TaskEvent>) e -> e != null && e.isSubmit());
        DataStream<JobEvent> jobFinished = jobs.filter((FilterFunction<JobEvent>) e -> e != null && e.isTerminal());

        DataStream<Tuple2<Long, Integer>> longestStagePerJob = taskSubmits
                .keyBy(TaskEvent::getJobId)
                .connect(jobFinished.keyBy(JobEvent::getJobId))
                .process(new LongestStageOnFinish(gapMs));

        DataStream<String> formatted = longestStagePerJob
                .map((MapFunction<Tuple2<Long, Integer>, String>) v -> "(" + v.f0 + "," + v.f1 + ")");

        SinkFunction<String> sink = outputPath == null ? new NoOpSink() : new LocalTextSink(outputPath);
        formatted.addSink((SinkFunction<String>) sinkOrTest(sink))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStageOnFinish
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long gapMs;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> finishTs;
        private transient ValueState<Boolean> emitted;

        LongestStageOnFinish(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            finishTs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent task, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Long finishTime = finishTs.value();
            long ts = task.timestamp;
            if (finishTime != null && ts > finishTime) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Integer curr = currentStageCount.value();
            if (curr == null) {
                curr = 0;
            }

            if (lastTs == null) {
                curr = 1;
            } else if (ts - lastTs < gapMs) {
                curr = curr + 1;
            } else {
                Integer max = maxStageCount.value();
                if (max == null) {
                    max = 0;
                }
                if (curr > max) {
                    maxStageCount.update(curr);
                }
                curr = 1;
            }

            lastSubmitTs.update(ts);
            currentStageCount.update(curr);
        }

        @Override
        public void processElement2(JobEvent job, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            long ts = job.timestamp;
            Long existingFinish = finishTs.value();
            if (existingFinish == null || ts < existingFinish) {
                finishTs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Long finishTime = finishTs.value();
            if (finishTime == null || timestamp != finishTime) {
                return;
            }

            Integer maxState = maxStageCount.value();
            int max = maxState == null ? 0 : maxState;

            Integer curr = currentStageCount.value();
            if (curr != null && curr > max) {
                max = curr;
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            emitted.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTs.clear();
        }
    }

    private static abstract class GzCsvSource<T> extends RichSourceFunction<T> {

        private final String path;
        private volatile boolean running = true;

        protected GzCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<T> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("Input path is null");
            }

            try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                 InputStream gzipIn = new GZIPInputStream(fileIn);
                 BufferedReader reader = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    line = line.trim();
                    if (line.isEmpty()) {
                        continue;
                    }

                    Parsed<T> parsed;
                    try {
                        parsed = parse(line);
                    } catch (Exception ignored) {
                        continue;
                    }

                    if (parsed == null || parsed.value == null) {
                        continue;
                    }

                    long ts = parsed.timestamp;
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(parsed.value, ts);
                        ctx.emitWatermark(new Watermark(ts - 1));
                    }
                }

                synchronized (ctx.getCheckpointLock()) {
                    ctx.emitWatermark(Watermark.MAX_WATERMARK);
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }

        protected abstract Parsed<T> parse(String line);

        protected static final class Parsed<T> implements Serializable {
            final T value;
            final long timestamp;

            Parsed(T value, long timestamp) {
                this.value = value;
                this.timestamp = timestamp;
            }
        }
    }

    private static final class TaskEventFileSource extends GzCsvSource<TaskEvent> {

        TaskEventFileSource(String path) {
            super(path);
        }

        @Override
        protected Parsed<TaskEvent> parse(String line) {
            TaskEvent event = TaskEvent.fromCsv(line);
            if (event == null) {
                return null;
            }
            return new Parsed<>(event, event.timestamp);
        }
    }

    private static final class JobEventFileSource extends GzCsvSource<JobEvent> {

        JobEventFileSource(String path) {
            super(path);
        }

        @Override
        protected Parsed<JobEvent> parse(String line) {
            JobEvent event = JobEvent.fromCsv(line);
            if (event == null) {
                return null;
            }
            return new Parsed<>(event, event.timestamp);
        }
    }

    private static final class NoOpSink extends RichSinkFunction<String> {
        @Override
        public void invoke(String value, Context context) {}
    }


    private static final class LocalTextSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient java.io.BufferedWriter writer;

        LocalTextSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path path = Paths.get(outputPath);
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer = Files.newBufferedWriter(
                    path,
                    StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.TRUNCATE_EXISTING);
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
