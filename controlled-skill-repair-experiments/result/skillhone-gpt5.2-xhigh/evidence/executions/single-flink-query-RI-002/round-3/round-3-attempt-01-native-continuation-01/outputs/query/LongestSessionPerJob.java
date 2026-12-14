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
import org.apache.flink.streaming.api.datastream.ConnectedStreams;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final Duration WATERMARK_OUT_OF_ORDERNESS = Duration.ofMinutes(1);

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        if (outputPath == null && out == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.getConfig().setGlobalJobParameters(params);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new TaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new JobEventSource(jobInput));

        WatermarkStrategy<TaskEvent> taskWms = WatermarkStrategy
                .<TaskEvent>forBoundedOutOfOrderness(WATERMARK_OUT_OF_ORDERNESS)
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMillis());

        WatermarkStrategy<JobEvent> jobWms = WatermarkStrategy
                .<JobEvent>forBoundedOutOfOrderness(WATERMARK_OUT_OF_ORDERNESS)
                .withTimestampAssigner((event, previousTimestamp) -> event.getTimestampMillis());

        DataStream<TaskEvent> taskSubmits = env
                .addSource(taskSource)
                .name("task-events")
                .setParallelism(1)
                .filter(e -> e != null && e.getEventType() == TaskEvent.SUBMIT)
                .name("task-submit-filter")
                .setParallelism(1)
                .assignTimestampsAndWatermarks(taskWms)
                .name("task-watermarks")
                .setParallelism(1);

        DataStream<JobEvent> jobFinishes = env
                .addSource(jobSource)
                .name("job-events")
                .setParallelism(1)
                .filter(e -> e != null && e.getEventType() == JobEvent.FINISH)
                .name("job-finish-filter")
                .setParallelism(1)
                .assignTimestampsAndWatermarks(jobWms)
                .name("job-watermarks")
                .setParallelism(1);

        long gapMicros = sesssize * 1_000_000L;

        ConnectedStreams<TaskEvent, JobEvent> connected = taskSubmits.connect(jobFinishes);

        DataStream<Tuple2<Long, Long>> result = connected
                .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                .process(new LongestStageOnJobFinish(gapMicros));

        result
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<Tuple2<Long, Long>>) sinkOrTest(new TupleFileSink(outputPath)))
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static java.nio.file.Path toNioPath(String path) {
        if (path == null) {
            throw new IllegalArgumentException("Path must not be null");
        }
        if (path.startsWith("file:")) {
            return java.nio.file.Paths.get(URI.create(path));
        }
        return java.nio.file.Paths.get(path);
    }


    private static class LongestStageOnJobFinish extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTsMicros;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTsMillis;
        private transient ValueState<Long> finishTsMicros;

        private LongestStageOnJobFinish(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMicros = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTsMicros", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTsMillis = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTsMillis", Long.class));
            finishTsMicros = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTsMicros", Long.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (value == null) {
                return;
            }

            Long ftMicros = finishTsMicros.value();
            long tsMicros = value.getTimestampMicros();
            if (ftMicros != null && tsMicros > ftMicros) {
                return;
            }

            Long lastTsMicros = lastSubmitTsMicros.value();
            long current = currentStageCount.value() == null ? 0L : currentStageCount.value();
            long max = maxStageCount.value() == null ? 0L : maxStageCount.value();

            if (lastTsMicros == null || current == 0L) {
                current = 1L;
            } else if (tsMicros - lastTsMicros > gapMicros) {
                max = Math.max(max, current);
                current = 1L;
            } else {
                current++;
            }

            lastSubmitTsMicros.update(tsMicros);
            currentStageCount.update(current);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            if (value == null) {
                return;
            }

            long tsMicros = value.getTimestampMicros();
            Long existingMicros = finishTsMicros.value();
            if (existingMicros == null || tsMicros > existingMicros) {
                finishTsMicros.update(tsMicros);
                long tsMillis = tsMicros / 1000L;
                finishTsMillis.update(tsMillis);
                ctx.timerService().registerEventTimeTimer(tsMillis);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long ftMillis = finishTsMillis.value();
            if (ftMillis == null || timestamp != ftMillis) {
                return;
            }

            long current = currentStageCount.value() == null ? 0L : currentStageCount.value();
            long max = maxStageCount.value() == null ? 0L : maxStageCount.value();
            max = Math.max(max, current);

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            lastSubmitTsMicros.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTsMillis.clear();
            finishTsMicros.clear();
        }
    }

    private static class TaskEventSource extends RichSourceFunction<TaskEvent> {

        private final String inputPath;
        private volatile boolean running = true;

        private TaskEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (inputPath == null) {
                throw new IllegalArgumentException("Missing required parameter: task_input");
            }

            try (InputStream fileIn = Files.newInputStream(toNioPath(inputPath));
                 InputStream in = inputPath.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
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

        private final String inputPath;
        private volatile boolean running = true;

        private JobEventSource(String inputPath) {
            this.inputPath = inputPath;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (inputPath == null) {
                throw new IllegalArgumentException("Missing required parameter: job_input");
            }

            try (InputStream fileIn = Files.newInputStream(toNioPath(inputPath));
                 InputStream in = inputPath.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

                String line;
                while (running && (line = reader.readLine()) != null) {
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

    private static class TupleFileSink extends RichSinkFunction<Tuple2<Long, Long>> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private TupleFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            java.nio.file.Path path = toNioPath(outputPath);
            java.nio.file.Path parent = path.getParent();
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
        public void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            if (value == null) {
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
}
