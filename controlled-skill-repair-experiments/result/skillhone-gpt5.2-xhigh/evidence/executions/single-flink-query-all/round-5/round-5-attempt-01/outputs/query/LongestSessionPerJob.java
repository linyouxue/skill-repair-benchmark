package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long END_OF_STREAM_TIMER = Long.MAX_VALUE - 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMicros());

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMicros());

        var taskStream = env
                .addSource(taskSourceOrTest(new TaskEventFileSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWatermarks);

        var jobStream = env
                .addSource(jobSourceOrTest(new JobEventFileSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWatermarks);

        var stageCounts = taskStream
                .filter(TaskEvent::isSubmit)
                .map(ev -> Tuple2.of(ev.getJobId(), 1L))
                .returns(Types.TUPLE(Types.LONG, Types.LONG))
                .keyBy(t -> t.f0)
                .window(EventTimeSessionWindows.withGap(Time.milliseconds((long) sesssize * 1_000_000L)))
                .sum(1)
                .name("stage-counts");

        var maxStagePerJob = stageCounts
                .keyBy(t -> t.f0)
                .process(new MaxPerJobProcessFunction())
                .name("max-stage-per-job");

        var finishedJobs = jobStream
                .filter(JobEvent::isTerminal)
                .map(JobEvent::getJobId)
                .returns(Types.LONG)
                .name("finished-jobs");

        var result = finishedJobs
                .connect(maxStagePerJob)
                .keyBy(id -> id, t -> t.f0)
                .process(new FinishedJobJoin())
                .name("result");

        @SuppressWarnings("unchecked")
        var sink = (org.apache.flink.streaming.api.functions.sink.SinkFunction<Tuple2<Long, Long>>) sinkOrTest(
                new Tuple2FileSink(outputPath));

        result.addSink(sink).setParallelism(1).name("output-sink");

        env.execute("LongestSessionPerJob");
    }

    private static class TaskEventFileSource extends RichSourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                return;
            }

            try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                 InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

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

    private static class JobEventFileSource extends RichSourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventFileSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                return;
            }

            try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                 InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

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

    private static class Tuple2FileSink extends RichSinkFunction<Tuple2<Long, Long>> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private Tuple2FileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                return;
            }

            Path out = Paths.get(outputPath);
            Path parent = out.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer = new BufferedWriter(new OutputStreamWriter(Files.newOutputStream(out), StandardCharsets.UTF_8));
        }

        @Override
        public void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            if (writer == null) {
                return;
            }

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

    private static class MaxPerJobProcessFunction
            extends KeyedProcessFunction<Long, Tuple2<Long, Long>, Tuple2<Long, Long>> {

        private transient ValueState<Long> max;
        private transient ValueState<Boolean> timerRegistered;

        @Override
        public void open(Configuration parameters) {
            max = getRuntimeContext().getState(new ValueStateDescriptor<>("max", Long.class));
            timerRegistered = getRuntimeContext().getState(new ValueStateDescriptor<>("timerRegistered", Boolean.class));
        }

        @Override
        public void processElement(Tuple2<Long, Long> value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long current = max.value();
            if (current == null || value.f1 > current) {
                max.update(value.f1);
            }

            Boolean registered = timerRegistered.value();
            if (registered == null || !registered) {
                ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER);
                timerRegistered.update(true);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long value = max.value();
            if (value != null) {
                out.collect(Tuple2.of(ctx.getCurrentKey(), value));
            }
            max.clear();
            timerRegistered.clear();
        }
    }

    private static class FinishedJobJoin
            extends KeyedCoProcessFunction<Long, Long, Tuple2<Long, Long>, Tuple2<Long, Long>> {

        private transient ValueState<Boolean> finished;
        private transient ValueState<Long> maxStage;
        private transient ValueState<Boolean> timerRegistered;

        @Override
        public void open(Configuration parameters) {
            finished = getRuntimeContext().getState(new ValueStateDescriptor<>("finished", Boolean.class));
            maxStage = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStage", Long.class));
            timerRegistered = getRuntimeContext().getState(new ValueStateDescriptor<>("timerRegistered", Boolean.class));
        }

        @Override
        public void processElement1(Long jobId, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            finished.update(true);
            registerEndTimerIfNeeded(ctx);
        }

        @Override
        public void processElement2(Tuple2<Long, Long> value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            maxStage.update(value.f1);
            registerEndTimerIfNeeded(ctx);
        }

        private void registerEndTimerIfNeeded(Context ctx) throws Exception {
            Boolean registered = timerRegistered.value();
            if (registered == null || !registered) {
                ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER);
                timerRegistered.update(true);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Boolean isFinished = finished.value();
            if (isFinished != null && isFinished) {
                Long value = maxStage.value();
                out.collect(Tuple2.of(ctx.getCurrentKey(), value == null ? 0L : value));
            }
            finished.clear();
            maxStage.clear();
            timerRegistered.clear();
        }
    }
}
