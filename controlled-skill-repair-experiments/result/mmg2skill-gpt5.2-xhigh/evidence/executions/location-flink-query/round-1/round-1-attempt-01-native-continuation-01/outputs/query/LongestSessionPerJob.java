package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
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
        final int sesssize = params.getInt("sesssize", 600);

        if (outputPath == null && out == null) {
            throw new IllegalArgumentException("Missing required parameter: --output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        WatermarkStrategy<TaskEvent> taskWm = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMillis());

        WatermarkStrategy<JobEvent> jobWm = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMillis());

        DataStream<TaskEvent> taskEvents = env
                .addSource(taskSourceOrTest(new TaskEventCsvSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWm);

        DataStream<JobEvent> jobEvents = env
                .addSource(jobSourceOrTest(new JobEventCsvSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWm);

        DataStream<Tuple2<Long, Long>> stageCounts = taskEvents
                .filter(e -> e.getEventType() == TaskEvent.EVENT_SUBMIT)
                .name("task-submit-events")
                .keyBy(TaskEvent::getJobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountAgg(), new StageCountWindowFunction())
                .name("stage-counts");

        DataStream<Long> terminalJobs = jobEvents
                .filter(JobEvent::isTerminal)
                .name("terminal-job-events")
                .map(JobEvent::getJobId)
                .returns(Types.LONG)
                .name("terminal-job-ids");

        DataStream<String> results = stageCounts
                .connect(terminalJobs)
                .keyBy(stage -> stage.f0, jobId -> jobId)
                .process(new EmitOnJobEnd(sesssize * 1000L))
                .name("results");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath));
        results.addSink(sink).name("output").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {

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

    private static class StageCountWindowFunction
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {

        @Override
        public void process(Long key, Context context, Iterable<Long> elements, Collector<Tuple2<Long, Long>> out) {
            long count = elements.iterator().next();
            out.collect(Tuple2.of(key, count));
        }
    }

    private static class EmitOnJobEnd
            extends KeyedCoProcessFunction<Long, Tuple2<Long, Long>, Long, String> {

        private final long sessionGapMillis;

        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> registeredTimer;
        private transient ValueState<Boolean> emitted;

        private EmitOnJobEnd(long sessionGapMillis) {
            this.sessionGapMillis = sessionGapMillis;
        }

        @Override
        public void open(Configuration parameters) {
            maxStageCount = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("maxStageCount", Types.LONG));
            registeredTimer = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("registeredTimer", Types.LONG));
            emitted = getRuntimeContext()
                    .getState(new ValueStateDescriptor<>("emitted", Types.BOOLEAN));
        }

        @Override
        public void processElement1(
                Tuple2<Long, Long> stageCount,
                Context ctx,
                Collector<String> out) throws Exception {
            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Long currentMax = maxStageCount.value();
            if (currentMax == null || stageCount.f1 > currentMax) {
                maxStageCount.update(stageCount.f1);
            }
        }

        @Override
        public void processElement2(Long jobId, Context ctx, Collector<String> out) throws Exception {
            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Long eventTs = ctx.timestamp();
            if (eventTs == null) {
                return;
            }

            long triggerTs = eventTs + sessionGapMillis;
            Long currentTimer = registeredTimer.value();

            if (currentTimer == null || triggerTs > currentTimer) {
                if (currentTimer != null) {
                    ctx.timerService().deleteEventTimeTimer(currentTimer);
                }
                ctx.timerService().registerEventTimeTimer(triggerTs);
                registeredTimer.update(triggerTs);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long currentTimer = registeredTimer.value();
            if (currentTimer == null || currentTimer != timestamp) {
                return;
            }

            Long max = maxStageCount.value();
            long maxValue = max == null ? 0L : max;
            out.collect("(" + ctx.getCurrentKey() + "," + maxValue + ")");

            emitted.update(true);
            maxStageCount.clear();
            registeredTimer.clear();
        }
    }

    private static class TaskEventCsvSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("Missing required parameter: --task_input");
            }

            try (InputStream fileIn = new FileInputStream(path);
                 InputStream inputStream = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(inputStream, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    TaskEvent event = TaskEvent.fromCsvLine(line);
                    if (event != null) {
                        synchronized (ctx.getCheckpointLock()) {
                            ctx.collect(event);
                        }
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static class JobEventCsvSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventCsvSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("Missing required parameter: --job_input");
            }

            try (InputStream fileIn = new FileInputStream(path);
                 InputStream inputStream = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(inputStream, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
                    JobEvent event = JobEvent.fromCsvLine(line);
                    if (event != null) {
                        synchronized (ctx.getCheckpointLock()) {
                            ctx.collect(event);
                        }
                    }
                }
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static class LocalTextFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            super.open(parameters);

            if (outputPath == null) {
                throw new IllegalArgumentException("Missing required parameter: --output");
            }

            Path outPath = Paths.get(outputPath);
            Path parent = outPath.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer = Files.newBufferedWriter(
                    outPath,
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
            super.close();
        }
    }
}
