package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import java.io.BufferedWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import org.apache.flink.api.common.functions.FilterFunction;
import org.apache.flink.api.common.functions.MapFunction;
import org.apache.flink.api.java.functions.KeySelector;
import org.apache.flink.api.common.eventtime.SerializableTimestampAssigner;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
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
import org.apache.flink.util.Collector;

public class LongestSessionPerJob extends AppBase {

    private static final int TASK_EVENT_SUBMIT = 0;
    private static final int JOB_EVENT_FINISH = 4;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        final long gapMicros = params.getLong("sesssize", 600L) * 1_000_000L;

        if (taskInput == null) {
            throw new IllegalArgumentException("Missing required parameter: task_input");
        }
        if (jobInput == null) {
            throw new IllegalArgumentException("Missing required parameter: job_input");
        }
        if (outputPath == null) {
            throw new IllegalArgumentException("Missing required parameter: output");
        }

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();

        DataStream<TaskEvent> taskStream;
        if (taskEvents != null) {
            taskStream = env.addSource(taskEvents);
        } else {
            taskStream =
                    env.readTextFile(taskInput)
                            .map(new ParseTaskEvent())
                            .filter(new NonNullTaskEvent());
        }

        DataStream<JobEvent> jobStream;
        if (jobEvents != null) {
            jobStream = env.addSource(jobEvents);
        } else {
            jobStream =
                    env.readTextFile(jobInput)
                            .map(new ParseJobEvent())
                            .filter(new NonNullJobEvent());
        }

        WatermarkStrategy<TaskEvent> taskWatermarks =
                WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                        .withTimestampAssigner(new TaskTimestampAssigner());

        WatermarkStrategy<JobEvent> jobWatermarks =
                WatermarkStrategy.<JobEvent>forMonotonousTimestamps()
                        .withTimestampAssigner(new JobTimestampAssigner());

        DataStream<Tuple2<Long, Long>> longestStagePerJob =
                taskStream
                        .assignTimestampsAndWatermarks(taskWatermarks)
                        .keyBy(new TaskJobIdKey())
                        .connect(
                                jobStream
                                        .assignTimestampsAndWatermarks(jobWatermarks)
                                        .keyBy(new JobJobIdKey()))
                        .process(new LongestStageAfterJobFinish(gapMicros));

        DataStream<String> formatted = longestStagePerJob.map(new FormatOutput());

        SinkFunction<String> sink = (SinkFunction<String>) sinkOrTest(new LocalTextSink(outputPath));
        formatted.addSink(sink).setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static class ParseTaskEvent implements MapFunction<String, TaskEvent> {
        @Override
        public TaskEvent map(String value) {
            return TaskEvent.fromCsvLine(value);
        }
    }

    private static class ParseJobEvent implements MapFunction<String, JobEvent> {
        @Override
        public JobEvent map(String value) {
            return JobEvent.fromCsvLine(value);
        }
    }

    private static class NonNullTaskEvent implements FilterFunction<TaskEvent> {
        @Override
        public boolean filter(TaskEvent value) {
            return value != null;
        }
    }

    private static class NonNullJobEvent implements FilterFunction<JobEvent> {
        @Override
        public boolean filter(JobEvent value) {
            return value != null;
        }
    }

    private static class TaskTimestampAssigner implements SerializableTimestampAssigner<TaskEvent> {
        @Override
        public long extractTimestamp(TaskEvent element, long recordTimestamp) {
            return element.timestamp;
        }
    }

    private static class JobTimestampAssigner implements SerializableTimestampAssigner<JobEvent> {
        @Override
        public long extractTimestamp(JobEvent element, long recordTimestamp) {
            return element.timestamp;
        }
    }

    private static class TaskJobIdKey implements KeySelector<TaskEvent, Long> {
        @Override
        public Long getKey(TaskEvent value) {
            return value.jobId;
        }
    }

    private static class JobJobIdKey implements KeySelector<JobEvent, Long> {
        @Override
        public Long getKey(JobEvent value) {
            return value.jobId;
        }
    }

    private static class FormatOutput implements MapFunction<Tuple2<Long, Long>, String> {
        @Override
        public String map(Tuple2<Long, Long> value) {
            return String.format("(%d,%d)", value.f0, value.f1);
        }
    }


    private static class LongestStageAfterJobFinish
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, Tuple2<Long, Long>> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Long> currentStageCount;
        private transient ValueState<Long> maxStageCount;
        private transient ValueState<Long> finishTs;
        private transient ValueState<Boolean> emitted;

        private LongestStageAfterJobFinish(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs =
                    getRuntimeContext().getState(
                            new ValueStateDescriptor<>("lastSubmitTs", Types.LONG));
            currentStageCount =
                    getRuntimeContext().getState(
                            new ValueStateDescriptor<>("currentStageCount", Types.LONG));
            maxStageCount =
                    getRuntimeContext().getState(
                            new ValueStateDescriptor<>("maxStageCount", Types.LONG));
            finishTs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("finishTs", Types.LONG));
            emitted =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("emitted", Types.BOOLEAN));
        }

        @Override
        public void processElement1(TaskEvent value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            if (value.eventType != TASK_EVENT_SUBMIT) {
                return;
            }

            long ts = value.timestamp;
            Long last = lastSubmitTs.value();
            Long count = currentStageCount.value();

            if (last == null || count == null) {
                lastSubmitTs.update(ts);
                currentStageCount.update(1L);
                return;
            }

            if (ts < last) {
                currentStageCount.update(count + 1L);
                return;
            }

            if (ts - last >= gapMicros) {
                Long max = maxStageCount.value();
                if (max == null || count > max) {
                    maxStageCount.update(count);
                }
                currentStageCount.update(1L);
            } else {
                currentStageCount.update(count + 1L);
            }

            lastSubmitTs.update(ts);
        }

        @Override
        public void processElement2(JobEvent value, Context ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            if (value.eventType != JOB_EVENT_FINISH) {
                return;
            }

            long ts = value.timestamp;
            Long currentFinishTs = finishTs.value();
            if (currentFinishTs == null || ts > currentFinishTs) {
                finishTs.update(ts);
                ctx.timerService().registerEventTimeTimer(ts);
            }
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<Tuple2<Long, Long>> out)
                throws Exception {
            if (Boolean.TRUE.equals(emitted.value())) {
                return;
            }

            Long currentFinishTs = finishTs.value();
            if (currentFinishTs == null || timestamp != currentFinishTs) {
                return;
            }

            long max = 0L;
            Long maxFromClosedStages = maxStageCount.value();
            if (maxFromClosedStages != null) {
                max = maxFromClosedStages;
            }

            Long current = currentStageCount.value();
            if (current != null && current > max) {
                max = current;
            }

            out.collect(Tuple2.of(ctx.getCurrentKey(), max));

            emitted.update(true);
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            finishTs.clear();
        }
    }

    private static class LocalTextSink extends RichSinkFunction<String> {

        private final String outputPath;

        private transient BufferedWriter writer;

        private LocalTextSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            Path path = Paths.get(outputPath);
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }

            writer =
                    Files.newBufferedWriter(
                            path,
                            StandardCharsets.UTF_8,
                            StandardOpenOption.CREATE,
                            StandardOpenOption.TRUNCATE_EXISTING);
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
                writer = null;
            }
        }
    }
}
