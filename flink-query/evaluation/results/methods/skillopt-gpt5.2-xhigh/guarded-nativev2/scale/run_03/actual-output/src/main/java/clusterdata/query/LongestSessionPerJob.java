package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple3;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final int KIND_TASK_SUBMIT = 0;
    private static final int KIND_JOB_DONE = 1;
    private static final long END_OF_STREAM_TIMER = Long.MAX_VALUE - 1;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            System.err.println("Missing required parameters: task_input, job_input, output");
            return;
        }

        final long gapUs = sesssize * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        WatermarkStrategy<TaskEvent> taskWm = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.timestamp);

        WatermarkStrategy<JobEvent> jobWm = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((event, previousTimestamp) -> event.timestamp);

        DataStream<TaskEvent> taskEventsStream = env
                .addSource(taskSourceOrTest(new GzippedTaskEventSource(taskInput)))
                .name("task-events")
                .assignTimestampsAndWatermarks(taskWm);

        DataStream<JobEvent> jobEventsStream = env
                .addSource(jobSourceOrTest(new GzippedJobEventSource(jobInput)))
                .name("job-events")
                .assignTimestampsAndWatermarks(jobWm);

        DataStream<Tuple3<Long, Long, Integer>> taskSubmits = taskEventsStream
                .filter(e -> e.eventType == TaskEvent.SUBMIT)
                .map(new MapFunction<TaskEvent, Tuple3<Long, Long, Integer>>() {
                    @Override
                    public Tuple3<Long, Long, Integer> map(TaskEvent e) {
                        return Tuple3.of(e.jobId, e.timestamp, KIND_TASK_SUBMIT);
                    }
                });

        DataStream<Tuple3<Long, Long, Integer>> jobDone = jobEventsStream
                .filter(JobEvent::isTerminal)
                .map(new MapFunction<JobEvent, Tuple3<Long, Long, Integer>>() {
                    @Override
                    public Tuple3<Long, Long, Integer> map(JobEvent e) {
                        return Tuple3.of(e.jobId, e.timestamp, KIND_JOB_DONE);
                    }
                });

        DataStream<String> result = taskSubmits
                .union(jobDone)
                .keyBy(new org.apache.flink.api.java.functions.KeySelector<Tuple3<Long, Long, Integer>, Long>() {
                    @Override
                    public Long getKey(Tuple3<Long, Long, Integer> value) {
                        return value.f0;
                    }
                })
                .process(new LongestStagePerFinishedJob(gapUs));

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalFileSink(outputPath));

        result
                .addSink(sink)
                .name("output")
                .setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerFinishedJob
            extends KeyedProcessFunction<Long, Tuple3<Long, Long, Integer>, String> {

        private final long gapUs;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Boolean> terminalSeen;

        private LongestStagePerFinishedJob(long gapUs) {
            this.gapUs = gapUs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Long.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Long.class));
            terminalSeen = getRuntimeContext().getState(new ValueStateDescriptor<>("terminalSeen", Boolean.class));
        }

        @Override
        public void processElement(
                Tuple3<Long, Long, Integer> value,
                Context ctx,
                Collector<String> out) throws Exception {

            long ts = value.f1;
            int kind = value.f2;

            if (kind == KIND_TASK_SUBMIT) {

                Long lastTs = lastSubmitTs.value();
                Long cur = currentStageCount.value();
                Long max = maxStageCount.value();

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
                    cur = cur + 1L;
                }

                lastSubmitTs.update(ts);
                currentStageCount.update(cur);
                maxStageCount.update(max);

            } else if (kind == KIND_JOB_DONE) {
                terminalSeen.update(true);
                ctx.timerService().registerEventTimeTimer(END_OF_STREAM_TIMER);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            if (timestamp != END_OF_STREAM_TIMER) {
                return;
            }

            Boolean terminal = terminalSeen.value();
            if (terminal == null || !terminal) {
                return;
            }

            Long cur = currentStageCount.value();
            Long max = maxStageCount.value();

            long curVal = cur == null ? 0L : cur;
            long maxVal = max == null ? 0L : max;

            out.collect("(" + ctx.getCurrentKey() + "," + Math.max(curVal, maxVal) + ")");

            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            terminalSeen.clear();
        }
    }

    private static final class GzippedTaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private GzippedTaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (InputStream fileIn = new FileInputStream(path);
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

    private static final class GzippedJobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private GzippedJobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (InputStream fileIn = new FileInputStream(path);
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

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String path;
        private transient BufferedWriter writer;

        private LocalFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File file = new File(path);
            File parent = file.getParentFile();
            if (parent != null && !parent.exists()) {
                //noinspection ResultOfMethodCallIgnored
                parent.mkdirs();
            }
            writer = new BufferedWriter(new FileWriter(file, false));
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
