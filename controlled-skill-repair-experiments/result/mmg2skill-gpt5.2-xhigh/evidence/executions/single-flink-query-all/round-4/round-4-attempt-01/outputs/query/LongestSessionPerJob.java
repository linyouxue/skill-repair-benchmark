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
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;

public class LongestSessionPerJob extends AppBase {

    private static final long MICROS_PER_SECOND = 1_000_000L;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);

        final int sesssizeSeconds = params.getInt("sesssize", 600);
        final long sessionGapMicros = sesssizeSeconds * MICROS_PER_SECOND;

        if (taskInput == null && AppBase.taskEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (jobInput == null && AppBase.jobEvents == null) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }
        if (outputPath == null && AppBase.out == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        // set up streaming execution environment
        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        WatermarkStrategy<TaskEvent> taskWatermarks = WatermarkStrategy
                .<TaskEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestamp);

        WatermarkStrategy<JobEvent> jobWatermarks = WatermarkStrategy
                .<JobEvent>forMonotonousTimestamps()
                .withTimestampAssigner((e, ts) -> e.timestamp);

        DataStream<TaskEvent> taskEvents = env
                .addSource(taskSourceOrTest(new GzipCsvTaskEventSource(taskInput)))
                .name("task-events-source")
                .assignTimestampsAndWatermarks(taskWatermarks);

        DataStream<JobEvent> jobEvents = env
                .addSource(jobSourceOrTest(new GzipCsvJobEventSource(jobInput)))
                .name("job-events-source")
                .assignTimestampsAndWatermarks(jobWatermarks);

        DataStream<TaskEvent> taskSubmits = taskEvents
                .filter(TaskEvent::isSubmit)
                .name("task-submit-events");

        DataStream<JobEvent> terminalJobs = jobEvents
                .filter(JobEvent::isTerminal)
                .name("terminal-job-events");

        SingleOutputStreamOperator<Tuple2<Long, Integer>> longestStagePerJob = taskSubmits
                .connect(terminalJobs)
                .keyBy(TaskEvent::getJobId, JobEvent::getJobId)
                .process(new LongestStagePerJob(sessionGapMicros))
                .name("longest-stage-per-job");

        DataStream<String> formatted = longestStagePerJob
                .map(t -> "(" + t.f0 + "," + t.f1 + ")")
                .name("format-output");

        @SuppressWarnings("unchecked")
        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalTextFileSink(outputPath));
        formatted.addSink(sink).name("output-sink").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerJob
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long sessionGapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> terminalJobTs;
        private transient ValueState<Boolean> emitted;

        private LongestStagePerJob(long sessionGapMicros) {
            this.sessionGapMicros = sessionGapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("maxStageCount", Integer.class));
            terminalJobTs = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("terminalJobTs", Long.class));
            emitted = getRuntimeContext().getState(
                    new ValueStateDescriptor<>("emitted", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            long ts = value.timestamp;
            Long termTs = terminalJobTs.value();
            if (termTs != null && ts > termTs) {
                return;
            }

            Long lastTs = lastSubmitTs.value();
            Integer cur = currentStageCount.value();
            Integer max = maxStageCount.value();

            if (cur == null) {
                cur = 0;
            }
            if (max == null) {
                max = 0;
            }

            if (lastTs == null) {
                cur = 1;
            } else if (ts - lastTs >= sessionGapMicros) {
                if (cur > max) {
                    max = cur;
                }
                cur = 1;
            } else {
                cur = cur + 1;
            }

            lastSubmitTs.update(ts);
            currentStageCount.update(cur);
            maxStageCount.update(max);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            long ts = value.timestamp;
            Long prevTs = terminalJobTs.value();

            if (prevTs == null || ts < prevTs) {
                if (prevTs != null) {
                    ctx.timerService().deleteEventTimeTimer(prevTs);
                }
                terminalJobTs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {

            Boolean alreadyEmitted = emitted.value();
            if (alreadyEmitted != null && alreadyEmitted) {
                return;
            }

            Integer cur = currentStageCount.value();
            Integer max = maxStageCount.value();

            if (cur == null) {
                cur = 0;
            }
            if (max == null) {
                max = 0;
            }

            if (cur > max) {
                max = cur;
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            emitted.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            terminalJobTs.clear();
        }
    }

    private static final class GzipCsvTaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private GzipCsvTaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("task_input is required when no test source is provided");
            }

            try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                 InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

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

    private static final class GzipCsvJobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private GzipCsvJobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            if (path == null) {
                throw new IllegalArgumentException("job_input is required when no test source is provided");
            }

            try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                 InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                 BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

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

    private static final class LocalTextFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient java.io.BufferedWriter writer;

        private LocalTextFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            if (outputPath == null) {
                throw new IllegalArgumentException("output is required when no test sink is provided");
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
        }
    }
}
