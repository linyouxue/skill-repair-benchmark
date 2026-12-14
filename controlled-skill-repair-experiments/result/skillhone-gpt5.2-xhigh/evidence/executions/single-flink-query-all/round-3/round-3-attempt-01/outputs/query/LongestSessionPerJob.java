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
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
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

    private static final long MILLIS_PER_SECOND = 1000L;

    public static void main(String[] args) throws Exception {
        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssizeSeconds = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: --task_input --job_input --output");
        }

        final long gapMs = sesssizeSeconds * MILLIS_PER_SECOND;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> taskEvents = env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)));
        DataStream<JobEvent> jobEvents = env.addSource(jobSourceOrTest(new JobEventSource(jobInput)));

        WatermarkStrategy<TaskEvent> taskWms = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestamp);

        WatermarkStrategy<JobEvent> jobWms = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestamp);

        DataStream<JobTaskMarker> submits = taskEvents
                .assignTimestampsAndWatermarks(taskWms)
                .filter(e -> e.eventType == TaskEvent.EVENT_TYPE_SUBMIT)
                .map(e -> JobTaskMarker.taskSubmit(e.jobId, e.timestamp))
                .returns(JobTaskMarker.class);

        DataStream<JobTaskMarker> jobEnds = jobEvents
                .assignTimestampsAndWatermarks(jobWms)
                .filter(e -> e.eventType == JobEvent.EVENT_TYPE_FINISH)
                .map(e -> JobTaskMarker.jobEnd(e.jobId, e.timestamp))
                .returns(JobTaskMarker.class);

        SingleOutputStreamOperator<Tuple2<Long, Integer>> longestStagePerJob = submits
                .union(jobEnds)
                .keyBy(e -> e.jobId)
                .process(new LongestStageProcessFunction(gapMs));

        DataStream<String> formatted = longestStagePerJob
                .map(t -> "(" + t.f0 + "," + t.f1 + ")");

        formatted
                .addSink((SinkFunction<String>) sinkOrTest(new LocalFileSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    public static final class JobTaskMarker implements java.io.Serializable {
        public static final int TYPE_TASK_SUBMIT = 0;
        public static final int TYPE_JOB_END = 1;

        public long jobId;
        public long timestamp;
        public int type;

        public JobTaskMarker() {
        }

        public JobTaskMarker(long jobId, long timestamp, int type) {
            this.jobId = jobId;
            this.timestamp = timestamp;
            this.type = type;
        }

        public static JobTaskMarker taskSubmit(long jobId, long timestamp) {
            return new JobTaskMarker(jobId, timestamp, TYPE_TASK_SUBMIT);
        }

        public static JobTaskMarker jobEnd(long jobId, long timestamp) {
            return new JobTaskMarker(jobId, timestamp, TYPE_JOB_END);
        }
    }

    public static final class LongestStageProcessFunction
            extends KeyedProcessFunction<Long, JobTaskMarker, Tuple2<Long, Integer>> {

        private final long gapMs;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> stageCloseTimerTs;
        private transient ValueState<Long> jobEndTimerTs;

        public LongestStageProcessFunction(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            stageCloseTimerTs = getRuntimeContext().getState(new ValueStateDescriptor<>("stageCloseTimerTs", Long.class));
            jobEndTimerTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTimerTs", Long.class));
        }

        @Override
        public void processElement(JobTaskMarker value, Context ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            if (value.type == JobTaskMarker.TYPE_TASK_SUBMIT) {
                processSubmit(value, ctx);
                return;
            }
            if (value.type == JobTaskMarker.TYPE_JOB_END) {
                processJobEnd(value, ctx);
            }
        }

        private void processSubmit(JobTaskMarker value, Context ctx) throws Exception {
            Long jobEndTs = jobEndTimerTs.value();
            if (jobEndTs != null && value.timestamp > jobEndTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Integer curCount = currentStageCount.value();
            Integer maxCount = maxStageCount.value();
            if (curCount == null) {
                curCount = 0;
            }
            if (maxCount == null) {
                maxCount = 0;
            }

            if (lastTs == null || (value.timestamp - lastTs) > gapMs) {
                if (curCount > 0) {
                    maxCount = Math.max(maxCount, curCount);
                }
                curCount = 1;
            } else {
                curCount = curCount + 1;
            }

            lastSubmitTs.update(value.timestamp);
            currentStageCount.update(curCount);
            maxStageCount.update(maxCount);

            long closeTs = value.timestamp + gapMs;
            stageCloseTimerTs.update(closeTs);
            ctx.timerService().registerEventTimeTimer(closeTs);
        }

        private void processJobEnd(JobTaskMarker value, Context ctx) throws Exception {
            Long existingEndTs = jobEndTimerTs.value();
            if (existingEndTs == null || value.timestamp > existingEndTs) {
                jobEndTimerTs.update(value.timestamp);
                ctx.timerService().registerEventTimeTimer(value.timestamp);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long stageTimer = stageCloseTimerTs.value();
            if (stageTimer != null && timestamp == stageTimer) {
                Integer curCount = currentStageCount.value();
                Integer maxCount = maxStageCount.value();
                if (curCount == null) {
                    curCount = 0;
                }
                if (maxCount == null) {
                    maxCount = 0;
                }

                if (curCount > 0) {
                    maxCount = Math.max(maxCount, curCount);
                }

                lastSubmitTs.clear();
                currentStageCount.update(0);
                maxStageCount.update(maxCount);
                stageCloseTimerTs.clear();
            }

            Long endTimer = jobEndTimerTs.value();
            if (endTimer != null && timestamp == endTimer) {
                Integer curCount = currentStageCount.value();
                Integer maxCount = maxStageCount.value();
                if (curCount == null) {
                    curCount = 0;
                }
                if (maxCount == null) {
                    maxCount = 0;
                }

                maxCount = Math.max(maxCount, curCount);
                out.collect(Tuple2.of(ctx.getCurrentKey(), maxCount));

                clearAllState();
            }
        }

        private void clearAllState() throws Exception {
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            stageCloseTimerTs.clear();
            jobEndTimerTs.clear();
        }
    }

    public static final class TaskEventSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        public TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(open(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    ctx.collect(TaskEvent.fromCsvLine(line));
                }
            }

            if (running) {
                ctx.emitWatermark(new Watermark(Long.MAX_VALUE));
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    public static final class JobEventSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        public JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(open(path), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    ctx.collect(JobEvent.fromCsvLine(line));
                }
            }

            if (running) {
                ctx.emitWatermark(new Watermark(Long.MAX_VALUE));
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static InputStream open(String path) throws IOException {
        InputStream in = Files.newInputStream(Paths.get(path));
        if (path.endsWith(".gz")) {
            return new GZIPInputStream(in);
        }
        return in;
    }

    public static final class LocalFileSink extends RichSinkFunction<String> {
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
                    StandardOpenOption.TRUNCATE_EXISTING,
                    StandardOpenOption.WRITE
            );
        }

        @Override
        public synchronized void invoke(String value, Context context) throws Exception {
            writer.write(value);
            writer.newLine();
        }

        @Override
        public void close() throws Exception {
            if (writer != null) {
                writer.flush();
                writer.close();
                writer = null;
            }
        }
    }
}
