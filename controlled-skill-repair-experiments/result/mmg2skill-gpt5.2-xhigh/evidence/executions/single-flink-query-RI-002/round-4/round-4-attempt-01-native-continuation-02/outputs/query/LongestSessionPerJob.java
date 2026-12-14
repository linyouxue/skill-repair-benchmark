package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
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
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long END_OF_STREAM_TIMER_TS = Long.MAX_VALUE - 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);

        final int sesssize = params.getInt("sesssize", 600);
        final long gapUs = sesssize * 1_000_000L;

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("Missing required parameter task_input");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("Missing required parameter job_input");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("Missing required parameter output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new TaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new JobEventSource(jobInput));

        DataStream<TaskEvent> tasks = env.addSource(taskSource).name("task-events");
        DataStream<JobEvent> jobs = env.addSource(jobSource).name("job-events");

        DataStream<TaskEvent> submits = tasks.filter(e -> e.eventType == TaskEvent.SUBMIT).name("task-submits");
        DataStream<JobEvent> terminalJobs =
                jobs.filter(e -> JobEvent.isTerminalEventType(e.eventType)).name("job-terminal-events");

        ConnectedStreams<TaskEvent, JobEvent> connected = submits.connect(terminalJobs).keyBy(t -> t.jobId, j -> j.jobId);

        DataStream<Tuple2<Long, Long>> perJobLongestStage =
                connected.process(new LongestStagePerJob(gapUs)).name("longest-stage-per-job");

        perJobLongestStage
                .addSink(
                        (org.apache.flink.streaming.api.functions.sink.SinkFunction<Tuple2<Long, Long>>)
                                sinkOrTest(new LocalTextFileSink(outputPath)))
                .name("local-file-sink")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerJob
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long gapUs;

        private transient ValueState<Long> lastSubmitTsUs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Boolean> hasTerminalEvent;
        private transient ValueState<Boolean> endTimerRegistered;

        private LongestStagePerJob(long gapUs) {
            this.gapUs = gapUs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTsUs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTsUs", Long.class));
            currentStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            hasTerminalEvent =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("hasTerminalEvent", Boolean.class));
            endTimerRegistered =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("endTimerRegistered", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Long lastTs = lastSubmitTsUs.value();
            Long cur = currentStageCount.value();
            Long max = maxStageCount.value();

            long ts = value.timestampUs;
            if (cur == null) {
                cur = 0L;
            }
            if (max == null) {
                max = 0L;
            }

            if (lastTs == null) {
                cur = 1L;
            } else if (ts - lastTs >= gapUs) {
                if (cur > max) {
                    max = cur;
                }
                cur = 1L;
            } else {
                cur = cur + 1;
            }

            lastSubmitTsUs.update(ts);
            currentStageCount.update(cur);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            hasTerminalEvent.update(true);

            Boolean registered = endTimerRegistered.value();
            if (registered == null || !registered) {
                ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER_TS);
                endTimerRegistered.update(true);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            Boolean terminal = hasTerminalEvent.value();
            if (terminal != null && terminal) {
                long cur = currentStageCount.value() == null ? 0L : currentStageCount.value();
                long max = maxStageCount.value() == null ? 0L : maxStageCount.value();
                if (cur > max) {
                    max = cur;
                }
                out.collect(Tuple2.of(ctx.getCurrentKey(), max));
            }

            lastSubmitTsUs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            hasTerminalEvent.clear();
            endTimerRegistered.clear();
        }
    }

    private static final class TaskEventSource extends RichSourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            long lastEmittedWm = Long.MIN_VALUE;

            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(
                                    new GZIPInputStream(Files.newInputStream(Paths.get(path))),
                                    StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    TaskEvent event = TaskEvent.fromCsvLine(line);
                    long ts = event.timestampMs;
                    long wm = ts - 1;

                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, ts);
                        if (wm > lastEmittedWm) {
                            ctx.emitWatermark(new Watermark(wm));
                            lastEmittedWm = wm;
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

        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            long lastEmittedWm = Long.MIN_VALUE;

            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(
                                    new GZIPInputStream(Files.newInputStream(Paths.get(path))),
                                    StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    JobEvent event = JobEvent.fromCsvLine(line);
                    long ts = event.timestampMs;
                    long wm = ts - 1;

                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, ts);
                        if (wm > lastEmittedWm) {
                            ctx.emitWatermark(new Watermark(wm));
                            lastEmittedWm = wm;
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

    private static final class LocalTextFileSink extends RichSinkFunction<Tuple2<Long, Long>> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File out = new File(outputPath);
            File parent = out.getParentFile();
            if (parent != null) {
                parent.mkdirs();
            }

            writer =
                    new BufferedWriter(
                            new OutputStreamWriter(new FileOutputStream(out, false), StandardCharsets.UTF_8));
        }

        @Override
        public void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            writer.write("(" + value.f0 + "," + value.f1 + ")");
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
