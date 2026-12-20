package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.zip.GZIPInputStream;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.KeyedStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.DiscardingSink;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.util.Collector;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final int sesssizeSeconds = params.getInt("sesssize", 600);
        final long gapUs = sesssizeSeconds * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        env.getConfig().setAutoWatermarkInterval(100L);


        SourceFunction<TaskEvent> taskSource =
                taskSourceOrTest(new GzipCsvSource<>(taskInput, TaskEvent::fromCsvLine));
        SourceFunction<JobEvent> jobSource =
                jobSourceOrTest(new GzipCsvSource<>(jobInput, JobEvent::fromCsvLine));

        DataStream<TaskEvent> tasks =
                env.addSource(taskSource)
                        .assignTimestampsAndWatermarks(
                                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                        .withTimestampAssigner((event, ts) -> event.timestamp));

        DataStream<JobEvent> jobs =
                env.addSource(jobSource)
                        .assignTimestampsAndWatermarks(
                                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                                        .withTimestampAssigner((event, ts) -> event.timestamp));

        KeyedStream<TaskEvent, Long> submitsByJob =
                tasks.filter(TaskEvent::isSubmit).keyBy(TaskEvent::getJobId);

        KeyedStream<JobEvent, Long> terminalJobsByJob =
                jobs.filter(JobEvent::isTerminal).keyBy(JobEvent::getJobId);

        DataStream<Tuple2<Long, Integer>> longestStageByJob =
                submitsByJob.connect(terminalJobsByJob).process(new LongestStagePerJob(gapUs));

        DataStream<String> formatted = longestStageByJob.map(t -> "(" + t.f0 + "," + t.f1 + ")");

        SinkFunction<String> defaultSink =
                outputPath == null ? new DiscardingSink<>() : new SingleFileSink(outputPath);

        formatted.addSink((SinkFunction<String>) sinkOrTest(defaultSink)).setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static final class LongestStagePerJob
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Integer>> {

        private final long gapUs;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> jobEndTs;
        private transient ValueState<Boolean> done;

        private LongestStagePerJob(long gapUs) {
            this.gapUs = gapUs;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            jobEndTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTs", Long.class));
            done = getRuntimeContext().getState(new ValueStateDescriptor<>("done", Boolean.class));
        }

        @Override
        public void processElement1(TaskEvent event, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(done.value())) {
                return;
            }

            Long last = lastSubmitTs.value();
            Integer curState = currentStageCount.value();
            int cur = curState == null ? 0 : curState;

            if (last != null && event.timestamp - last >= gapUs) {
                updateMax(cur);
                cur = 0;
            }

            cur += 1;
            currentStageCount.update(cur);
            lastSubmitTs.update(event.timestamp);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<Tuple2<Long, Integer>> out)
                throws Exception {
            if (Boolean.TRUE.equals(done.value())) {
                return;
            }

            Long existingEnd = jobEndTs.value();
            long endTs = event.timestamp;

            if (existingEnd == null || endTs < existingEnd) {
                jobEndTs.update(endTs);
                ctx.timerService().registerEventTimeTimer(endTs);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Integer>> out) throws Exception {
            Long endTs = jobEndTs.value();
            if (endTs == null || timestamp != endTs || Boolean.TRUE.equals(done.value())) {
                return;
            }

            Integer cur = currentStageCount.value();
            if (cur != null && cur > 0) {
                updateMax(cur);
            }

            Integer max = maxStageCount.value();
            out.collect(Tuple2.of(ctx.getCurrentKey(), max == null ? 0 : max));

            done.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            jobEndTs.clear();
        }

        private void updateMax(int stageCount) throws Exception {
            Integer max = maxStageCount.value();
            if (max == null || stageCount > max) {
                maxStageCount.update(stageCount);
            }
        }
    }

    private static final class SingleFileSink extends RichSinkFunction<String> {
        private final String path;
        private transient BufferedWriter writer;

        private SingleFileSink(String path) {
            this.path = path;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            writer =
                    Files.newBufferedWriter(
                            Paths.get(path),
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

    @FunctionalInterface
    private interface CsvParser<T> extends java.io.Serializable {
        T parse(String line);
    }

    private static final class GzipCsvSource<T> implements SourceFunction<T> {
        private final String path;
        private final CsvParser<T> parser;
        private volatile boolean running = true;

        private GzipCsvSource(String path, CsvParser<T> parser) {
            this.path = path;
            this.parser = parser;
        }

        @Override
        public void run(SourceContext<T> ctx) throws Exception {
            if (path == null) {
                return;
            }

            try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                    InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                    BufferedReader reader =
                            new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    line = line.trim();
                    if (line.isEmpty()) {
                        continue;
                    }

                    T event = parser.parse(line);
                    if (event != null) {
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
}
