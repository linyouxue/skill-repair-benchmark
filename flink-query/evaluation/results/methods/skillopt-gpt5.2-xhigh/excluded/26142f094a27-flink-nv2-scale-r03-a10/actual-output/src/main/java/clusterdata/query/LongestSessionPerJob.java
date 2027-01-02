package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileWriter;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Objects;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final int TASK_EVENT_TYPE_SUBMIT = 0;
    private static final int JOB_EVENT_TYPE_FINISH = 4;

    private static final byte EVENT_KIND_TASK_SUBMIT = 0;
    private static final byte EVENT_KIND_JOB_FINISH = 1;

    public static final class JobStageEvent {
        public long jobId;
        public byte kind;

        public JobStageEvent() {}

        public JobStageEvent(long jobId, byte kind) {
            this.jobId = jobId;
            this.kind = kind;
        }
    }

    private static final class TaskEventGzipSource implements SourceFunction<TaskEvent> {
        private final String path;
        private volatile boolean running = true;

        private TaskEventGzipSource(String path) {
            this.path = Objects.requireNonNull(path, "task_input must not be null");
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            final Object lock = ctx.getCheckpointLock();
            try (FileInputStream fis = new FileInputStream(path);
                 GZIPInputStream gis = new GZIPInputStream(fis);
                 InputStreamReader isr = new InputStreamReader(gis, StandardCharsets.UTF_8);
                 BufferedReader br = new BufferedReader(isr)) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent evt = TaskEvent.fromCsvLine(line);
                    synchronized (lock) {
                        ctx.collectWithTimestamp(evt, evt.timestamp);
                        ctx.emitWatermark(new Watermark(evt.timestamp));
                    }
                }
            }

            synchronized (lock) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class JobEventGzipSource implements SourceFunction<JobEvent> {
        private final String path;
        private volatile boolean running = true;

        private JobEventGzipSource(String path) {
            this.path = Objects.requireNonNull(path, "job_input must not be null");
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            final Object lock = ctx.getCheckpointLock();
            try (FileInputStream fis = new FileInputStream(path);
                 GZIPInputStream gis = new GZIPInputStream(fis);
                 InputStreamReader isr = new InputStreamReader(gis, StandardCharsets.UTF_8);
                 BufferedReader br = new BufferedReader(isr)) {

                String line;
                while (running && (line = br.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent evt = JobEvent.fromCsvLine(line);
                    synchronized (lock) {
                        ctx.collectWithTimestamp(evt, evt.timestamp);
                        ctx.emitWatermark(new Watermark(evt.timestamp));
                    }
                }
            }

            synchronized (lock) {
                ctx.emitWatermark(Watermark.MAX_WATERMARK);
            }
        }

        @Override
        public void cancel() {
            running = false;
        }
    }

    private static final class LocalTextFileSink extends RichSinkFunction<String> {
        private final String path;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String path) {
            this.path = Objects.requireNonNull(path, "output must not be null");
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File outFile = new File(path);
            File parent = outFile.getParentFile();
            if (parent != null && !parent.exists() && !parent.mkdirs()) {
                throw new IllegalStateException("Failed to create output directory: " + parent);
            }
            writer = new BufferedWriter(new FileWriter(outFile, false));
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

    private static final class LongestStagePerJobProcess extends KeyedProcessFunction<Long, JobStageEvent, Tuple2<Long, Long>> {
        private final long gapMs;

        private transient ValueState<Long> lastSubmitTsMs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTimerTsMs;

        private LongestStagePerJobProcess(long gapMs) {
            this.gapMs = gapMs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTsMs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            finishTimerTsMs = getRuntimeContext().getState(new ValueStateDescriptor<>("finishTimerTsMs", Long.class));
        }

        @Override
        public void processElement(JobStageEvent value, Context ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            long ts = ctx.timestamp() == null ? 0L : ctx.timestamp();

            if (value.kind == EVENT_KIND_TASK_SUBMIT) {
                Long lastTs = lastSubmitTsMs.value();
                long curCnt = currentStageCount.value() == null ? 0L : currentStageCount.value();
                long maxCnt = maxStageCount.value() == null ? 0L : maxStageCount.value();

                if (lastTs != null && ts - lastTs >= gapMs) {
                    maxCnt = Math.max(maxCnt, curCnt);
                    curCnt = 0L;
                }

                curCnt += 1L;
                currentStageCount.update(curCnt);
                maxStageCount.update(maxCnt);
                lastSubmitTsMs.update(ts);
                return;
            }

            if (value.kind == EVENT_KIND_JOB_FINISH) {
                Long existingTimer = finishTimerTsMs.value();
                if (existingTimer == null || ts > existingTimer) {
                    finishTimerTsMs.update(ts);
                    ctx.timerService().registerEventTimeTimer(ts);
                }
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out) throws Exception {
            Long expected = finishTimerTsMs.value();
            if (expected == null || expected != timestamp) {
                return;
            }

            long curCnt = currentStageCount.value() == null ? 0L : currentStageCount.value();
            long maxCnt = maxStageCount.value() == null ? 0L : maxStageCount.value();
            maxCnt = Math.max(maxCnt, curCnt);

            out.collect(Tuple2.of(ctx.getCurrentKey(), maxCnt));

            lastSubmitTsMs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTimerTsMs.clear();
        }
    }

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssizeSeconds = params.getInt("sesssize", 600);
        final long gapMs = sesssizeSeconds * 1000L;

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskStream = env.addSource(
                taskSourceOrTest(new TaskEventGzipSource(taskInput))
        );

        DataStream<JobEvent> jobStream = env.addSource(
                jobSourceOrTest(new JobEventGzipSource(jobInput))
        );

        DataStream<JobStageEvent> submits = taskStream
                .filter(e -> e.eventType == TASK_EVENT_TYPE_SUBMIT)
                .map(e -> new JobStageEvent(e.jobId, EVENT_KIND_TASK_SUBMIT));

        DataStream<JobStageEvent> finishes = jobStream
                .filter(e -> e.eventType == JOB_EVENT_TYPE_FINISH)
                .map(e -> new JobStageEvent(e.jobId, EVENT_KIND_JOB_FINISH));

        DataStream<Tuple2<Long, Long>> result = submits
                .union(finishes)
                .keyBy(e -> e.jobId)
                .process(new LongestStagePerJobProcess(gapMs));

        DataStream<String> outLines = result
                .map(t -> "(" + t.f0 + "," + t.f1 + ")");

        outLines
                .addSink((org.apache.flink.streaming.api.functions.sink.SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath)))
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

}
