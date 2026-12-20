package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.FilterFunction;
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
import java.io.FileInputStream;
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
        final int sesssizeSeconds = params.getInt("sesssize", 600);

        if (AppBase.taskEvents == null && taskInput == null) {
            throw new IllegalArgumentException("Required argument: --task_input");
        }
        if (AppBase.jobEvents == null && jobInput == null) {
            throw new IllegalArgumentException("Required argument: --job_input");
        }
        if (AppBase.out == null && outputPath == null) {
            throw new IllegalArgumentException("Required argument: --output");
        }

        long sessionGapMicros = sesssizeSeconds * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskEvents = env
                .addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                .name("task-events");

        DataStream<JobEvent> jobEvents = env
                .addSource(jobSourceOrTest(new JobEventSource(jobInput)))
                .name("job-events");

        DataStream<TaskEvent> submitEvents = taskEvents
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((event, ts) -> event.getTimestamp()))
                .filter((FilterFunction<TaskEvent>) event -> event.getEventType() == TaskEvent.EVENT_SUBMIT)
                .name("task-submit-events");

        DataStream<JobEvent> terminalJobEvents = jobEvents
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((event, ts) -> event.getTimestamp()))
                .filter((FilterFunction<JobEvent>) JobEvent::isTerminal)
                .name("terminal-job-events");

        KeyedStream<TaskEvent, Long> submitByJob = submitEvents.keyBy(TaskEvent::getJobId);
        KeyedStream<JobEvent, Long> terminalByJob = terminalJobEvents.keyBy(JobEvent::getJobId);

        DataStream<Tuple2<Long, Integer>> result = submitByJob
                .connect(terminalByJob)
                .process(new LongestStagePerJob(sessionGapMicros))
                .name("longest-stage-per-job");

        @SuppressWarnings("unchecked")
        SinkFunction<Tuple2<Long, Integer>> sink = (SinkFunction<Tuple2<Long, Integer>>) sinkOrTest(new LocalFileSink(outputPath));

        result
                .addSink(sink)
                .setParallelism(1)
                .name("output");

        env.execute("LongestSessionPerJob");
    }

    public static class TaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream fis = new FileInputStream(path);
                 InputStream is = path.endsWith(".gz") ? new GZIPInputStream(fis) : fis;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = TaskEvent.fromCsv(line);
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

    public static class JobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream fis = new FileInputStream(path);
                 InputStream is = path.endsWith(".gz") ? new GZIPInputStream(fis) : fis;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = JobEvent.fromCsv(line);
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

    public static class LocalFileSink extends RichSinkFunction<Tuple2<Long, Integer>> {

        private final String outputPath;
        private transient BufferedWriter writer;

        public LocalFileSink(String outputPath) {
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
        public void invoke(Tuple2<Long, Integer> value, Context context) throws Exception {
            writer.write(value.toString());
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

    public static class LongestStagePerJob extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long sessionGapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> finishTs;
        private transient ValueState<Boolean> emitted;

        public LongestStagePerJob(long sessionGapMicros) {
            this.sessionGapMicros = sessionGapMicros;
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
        public void processElement1(TaskEvent event, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long finishTime = finishTs.value();
            if (finishTime != null && event.getTimestamp() > finishTime) {
                return;
            }

            long ts = event.getTimestamp();
            Long last = lastSubmitTs.value();

            Integer current = currentStageCount.value();
            if (current == null) {
                current = 0;
            }

            if (last != null && ts - last > sessionGapMicros) {
                Integer max = maxStageCount.value();
                if (max == null) {
                    max = 0;
                }
                maxStageCount.update(Math.max(max, current));
                current = 0;
            }

            currentStageCount.update(current + 1);
            lastSubmitTs.update(ts);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            if (!event.isTerminal()) {
                return;
            }

            Long existingFinish = finishTs.value();
            if (existingFinish == null || event.getTimestamp() < existingFinish) {
                finishTs.update(event.getTimestamp());
                ctx.timerService().registerEventTimeTimer(event.getTimestamp());
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long finishTime = finishTs.value();
            if (finishTime == null || finishTime != timestamp) {
                return;
            }
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Integer max = maxStageCount.value();
            if (max == null) {
                max = 0;
            }

            Integer current = currentStageCount.value();
            if (current != null) {
                max = Math.max(max, current);
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            emitted.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTs.clear();
        }
    }
}
