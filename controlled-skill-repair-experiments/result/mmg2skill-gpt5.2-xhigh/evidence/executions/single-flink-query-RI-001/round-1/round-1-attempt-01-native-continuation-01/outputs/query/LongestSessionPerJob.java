package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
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
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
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

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssizeSeconds = params.getInt("sesssize", 600);

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();


        env.getConfig().setAutoWatermarkInterval(1L);

        SourceFunction<TaskEvent> taskSource =
                taskSourceOrTest(new TaskEventsFileSource(taskInput));
        SourceFunction<JobEvent> jobSource =
                jobSourceOrTest(new JobEventsFileSource(jobInput));

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        long gapMicros = sesssizeSeconds * 1_000_000L;

        WatermarkStrategy<TaskEvent> taskWm =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestamp);
        WatermarkStrategy<JobEvent> jobWm =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner((e, ts) -> e.timestamp);

        DataStream<TaskEvent> submitEvents =
                env.addSource(taskSource)
                        .name("task-events")
                        .assignTimestampsAndWatermarks(taskWm)
                        .filter(e -> e.eventType == TaskEvent.SUBMIT)
                        .name("task-submits");

        DataStream<JobEvent> finishedJobs =
                env.addSource(jobSource)
                        .name("job-events")
                        .assignTimestampsAndWatermarks(jobWm)
                        .filter(JobEvent::isTerminal)
                        .name("job-terminal");

        DataStream<Tuple2<Long, Integer>> longestStagePerJob =
                submitEvents
                        .connect(finishedJobs)
                        .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                        .process(new LongestStageWhenJobFinished(gapMicros))
                        .name("longest-stage-per-job");

        DataStream<String> outputLines =
                longestStagePerJob.map(
                        (MapFunction<Tuple2<Long, Integer>, String>)
                                t -> "(" + t.f0 + "," + t.f1 + ")");

        outputLines
                .addSink(sinkOrTest(new LocalFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStageWhenJobFinished
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> finishTs;
        private transient ValueState<Long> emitTimerTs;
        private transient ValueState<Boolean> emitted;

        private LongestStageWhenJobFinished(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            finishTs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTs", Long.class));
            emitTimerTs = getRuntimeContext().getState(new ValueStateDescriptor<>("emitTimerTs", Long.class));
            emitted = getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long finishedAt = finishTs.value();
            if (finishedAt != null && value.timestamp > finishedAt) {
                return;
            }

            Long last = lastSubmitTs.value();
            int current = currentStageCount.value() == null ? 0 : currentStageCount.value();

            if (last == null || value.timestamp - last >= gapMicros) {
                current = 0;
            }

            current += 1;
            currentStageCount.update(current);
            lastSubmitTs.update(value.timestamp);

            Integer max = maxStageCount.value();
            if (max == null || current > max) {
                maxStageCount.update(current);
            }
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            long ts = value.timestamp;
            Long currentFinish = finishTs.value();
            if (currentFinish == null || ts > currentFinish) {
                finishTs.update(ts);

                long emitAt = ts + gapMicros;
                Long previousTimer = emitTimerTs.value();
                if (previousTimer != null) {
                    ctx.timerService().deleteEventTimeTimer(previousTimer);
                }
                emitTimerTs.update(emitAt);
                ctx.timerService().registerEventTimeTimer(emitAt);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            Long emitAt = emitTimerTs.value();
            if (emitAt == null || emitAt != timestamp) {
                return;
            }

            Integer max = maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0 : max));

            emitted.update(true);

            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTs.clear();
            emitTimerTs.clear();
        }
    }

    private static final class TaskEventsFileSource implements SourceFunction<TaskEvent>, Serializable {

        private final String path;
        private volatile boolean running = true;

        private TaskEventsFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                return;
            }

            Path p = Paths.get(path);
            try (InputStream fileIn = Files.newInputStream(p);
                    InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                    BufferedReader reader =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    ctx.collect(TaskEvent.fromCsvLine(line));
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class JobEventsFileSource implements SourceFunction<JobEvent>, Serializable {

        private final String path;
        private volatile boolean running = true;

        private JobEventsFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                return;
            }

            Path p = Paths.get(path);
            try (InputStream fileIn = Files.newInputStream(p);
                    InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                    BufferedReader reader =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    ctx.collect(JobEvent.fromCsvLine(line));
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient java.io.BufferedWriter writer;

        private LocalFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (path == null) {
                return;
            }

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
                            StandardOpenOption.TRUNCATE_EXISTING);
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
