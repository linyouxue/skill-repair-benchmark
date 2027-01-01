package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        SourceFunction<TaskEvent> taskSource;
        if (taskEvents == null) {
            if (taskInput == null) {
                throw new IllegalArgumentException("Missing required parameter: task_input");
            }
            taskSource = new TaskEventSource(taskInput);
        } else {
            taskSource = taskEvents;
        }

        SourceFunction<JobEvent> jobSource;
        if (jobEvents == null) {
            if (jobInput == null) {
                throw new IllegalArgumentException("Missing required parameter: job_input");
            }
            jobSource = new JobEventSource(jobInput);
        } else {
            jobSource = jobEvents;
        }

        DataStream<TaskEvent> tasks = env
                .addSource(taskSource)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMs()));

        DataStream<JobEvent> jobs = env
                .addSource(jobSource)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((e, ts) -> e.getTimestampMs()));

        long sessionGapMs = sesssize * 1000L;

        SingleOutputStreamOperator<String> result = tasks
                .keyBy(TaskEvent::getJobId)
                .connect(jobs.keyBy(JobEvent::getJobId))
                .process(new LongestStagePerFinishedJob(sessionGapMs));

        SinkFunction<String> sink;
        if (out == null) {
            if (outputPath == null) {
                throw new IllegalArgumentException("Missing required parameter: output");
            }
            sink = new LocalTextFileSink(outputPath);
        } else {
            //noinspection unchecked
            sink = (SinkFunction<String>) out;
        }

        result.addSink(sink).setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerFinishedJob
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long sessionGapMs;

        private transient ValueState<Long> lastSubmitTsMs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTsMs;
        private transient ValueState<Boolean> emitted;

        private LongestStagePerFinishedJob(long sessionGapMs) {
            this.sessionGapMs = sessionGapMs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTsMs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTsMs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent task, Context ctx, Collector<String> out) throws Exception {
            if (!task.isSubmit()) {
                return;
            }

            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Long finish = finishTsMs.value();
            long ts = task.getTimestampMs();
            if (finish != null && ts > finish) {
                return;
            }

            Long last = lastSubmitTsMs.value();
            Long cur = currentStageCount.value();
            Long max = maxStageCount.value();

            if (cur == null) {
                cur = 0L;
            }
            if (max == null) {
                max = 0L;
            }

            if (last == null) {
                cur = 1L;
            } else if (ts - last >= sessionGapMs) {
                max = Math.max(max, cur);
                cur = 1L;
            } else {
                cur = cur + 1L;
            }

            lastSubmitTsMs.update(ts);
            currentStageCount.update(cur);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent job, Context ctx, Collector<String> out) throws Exception {
            if (!job.isTerminal()) {
                return;
            }

            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            long ts = job.getTimestampMs();
            Long finish = finishTsMs.value();
            if (finish == null || ts < finish) {
                finishTsMs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long finish = finishTsMs.value();
            if (finish == null || timestamp != finish) {
                return;
            }

            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Long cur = currentStageCount.value();
            Long max = maxStageCount.value();
            long longest = Math.max(cur == null ? 0L : cur, max == null ? 0L : max);

            out.collect("(" + ctx.getCurrentKey() + "," + longest + ")");

            emitted.update(true);
            lastSubmitTsMs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTsMs.clear();
        }
    }

    private static final class TaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(openPossiblyCompressed(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsvLine(line);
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

    private static final class JobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(openPossiblyCompressed(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsvLine(line);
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

    private static InputStream openPossiblyCompressed(String path) throws IOException {
        InputStream in = Files.newInputStream(Path.of(path));
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    private static final class LocalTextFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path outPath = Path.of(path);
            Path parent = outPath.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            writer = new BufferedWriter(new OutputStreamWriter(
                    Files.newOutputStream(outPath, StandardOpenOption.CREATE, StandardOpenOption.TRUNCATE_EXISTING),
                    StandardCharsets.UTF_8));
        }

        @Override
        public void invoke(String value, Context context) throws Exception {
            writer.write(value);
            writer.newLine();
        }

        @Override
        public void close() throws Exception {
            if (writer != null) {
                writer.close();
            }
        }
    }
}
