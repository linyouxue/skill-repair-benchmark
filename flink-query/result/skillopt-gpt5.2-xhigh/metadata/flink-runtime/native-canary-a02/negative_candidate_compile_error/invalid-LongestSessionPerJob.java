package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;
import org.apache.flink.api.common.functions.FilterFunction;
import org.apache.flink.api.common.state.ValueState;
import org.apache.flink.api.common.state.ValueStateDescriptor;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.co.KeyedCoProcessFunction;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;
import org.apache.flink.util.Collector;

public class LongestSessionPerJob extends AppBase {

    private static final int JOB_EVENT_FAIL = 3;
    private static final int JOB_EVENT_FINISH = 4;
    private static final int JOB_EVENT_KILL = 5;
    private static final int JOB_EVENT_LOST = 6;

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        final int sesssize = params.getInt("sesssize", 600);

        if (taskInput == null || jobInput == null || outputPath == null) {
            throw new IllegalArgumentException("Required parameters: task_input, job_input, output");
        }

        final long gapMicros = sesssize * 1_000_000L;

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setParallelism(1);

        DataStream<TaskEvent> taskEventsStream =
                env.addSource(taskSourceOrTest(new TaskEventSource(taskInput)))
                        .name("task-events");
        DataStream<JobEvent> jobEventsStream =
                env.addSource(jobSourceOrTest(new JobEventSource(jobInput))).name("job-events");

        DataStream<TaskEvent> submits =
                taskEventsStream.filter((FilterFunction<TaskEvent>) e -> e.eventType == TaskEvent.SUBMIT);

        DataStream<String> results =
                submits.keyBy(TaskEvent::getJobId)
                        .connect(jobEventsStream.keyBy(JobEvent::getJobId))
                        .process(new LongestStagePerFinishedJob(gapMicros))
                        .name("longest-stage-per-job");

        // AppBase.sinkOrTest uses raw generics for testing.
        @SuppressWarnings("unchecked")
        org.apache.flink.streaming.api.functions.sink.SinkFunction<String> sink =
                (org.apache.flink.streaming.api.functions.sink.SinkFunction<String>)
                        sinkOrTest(new LocalFileSink(outputPath));

        results.addSink(sink).name("output").setParallelism(1);

        env.execute("LongestSessionPerJob");
    }

    private static boolean isJobTerminalEvent(int eventType) {
        return eventType == JOB_EVENT_FAIL
                || eventType == JOB_EVENT_FINISH
                || eventType == JOB_EVENT_KILL
                || eventType == JOB_EVENT_LOST;
    }

    private static final class LongestStagePerFinishedJob
            extends KeyedCoProcessFunction<Long, TaskEvent, JobEvent, String> {

        private final long gapMicros;

        private transient ValueState<Long> lastSubmitTs;
        private transient ValueState<Integer> currentStageCount;
        private transient ValueState<Integer> maxStageCount;
        private transient ValueState<Long> stageGapTimerTs;
        private transient ValueState<Long> jobEndTs;
        private transient ValueState<Long> jobEndTimerTs;

        private LongestStagePerFinishedJob(long gapMicros) {
            this.gapMicros = gapMicros;
        }

        @Override
        public void open(Configuration parameters) {
            lastSubmitTs = getRuntimeContext().getState(new ValueStateDescriptor<>("lastSubmitTs", Long.class));
            currentStageCount =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("currentStageCount", Integer.class));
            maxStageCount = getRuntimeContext().getState(new ValueStateDescriptor<>("maxStageCount", Integer.class));
            stageGapTimerTs =
                    getRuntimeContext().getState(new ValueStateDescriptor<>("stageGapTimerTs", Long.class));
            jobEndTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTs", Long.class));
            jobEndTimerTs = getRuntimeContext().getState(new ValueStateDescriptor<>("jobEndTimerTs", Long.class));
        }

        @Override
        public void processElement1(TaskEvent event, Context ctx, Collector<String> out) throws Exception {
            Long end = jobEndTs.value();
            if (end != null && event.timestamp > end) {
                return;
            }

            Integer curCount = currentStageCount.value();
            if (curCount == null) {
                curCount = 0;
            }

            Long lastTs = lastSubmitTs.value();
            if (lastTs != null && event.timestamp - lastTs >= gapMicros) {
                finalizeStage();
                curCount = 0;
                lastTs = null;
            }

            curCount++;
            currentStageCount.update(curCount);
            lastSubmitTs.update(event.timestamp);

            Long oldTimer = stageGapTimerTs.value();
            if (oldTimer != null) {
                ctx.timerService().deleteEventTimeTimer(oldTimer);
            }
            long newTimer = event.timestamp + gapMicros;
            stageGapTimerTs.update(newTimer);
            ctx.timerService().registerEventTimeTimer(newTimer);
        }

        @Override
        public void processElement2(JobEvent event, Context ctx, Collector<String> out) throws Exception {
            if (!isJobTerminalEvent(event.eventType)) {
                return;
            }

            Long existing = jobEndTs.value();
            long newEnd = existing == null ? event.timestamp : Math.max(existing, event.timestamp);
            jobEndTs.update(newEnd);

            Long oldTimer = jobEndTimerTs.value();
            if (oldTimer != null) {
                ctx.timerService().deleteEventTimeTimer(oldTimer);
            }
            jobEndTimerTs.update(newEnd);
            ctx.timerService().registerEventTimeTimer(newEnd);
        }

        @Override
        public void onTimer(long timestamp, OnTimerContext ctx, Collector<String> out) throws Exception {
            Long jobTimer = jobEndTimerTs.value();
            if (jobTimer != null && timestamp == jobTimer) {
                finalizeStage();
                Integer max = maxStageCount.value();
                int maxVal = max == null ? 0 : max;
                out.collect("(" + ctx.getCurrentKey() + "," + maxVal + ")");
                clearAllTimers(ctx);
                clearAllState();
                return;
            }

            Long stageTimer = stageGapTimerTs.value();
            if (stageTimer != null && timestamp == stageTimer) {
                finalizeStage();
                stageGapTimerTs.clear();
                lastSubmitTs.clear();
                currentStageCount.clear();
            }
        }

        private void finalizeStage() throws Exception {
            Integer cur = currentStageCount.value();
            if (cur == null || cur == 0) {
                return;
            }
            Integer max = maxStageCount.value();
            int maxVal = max == null ? 0 : max;
            if (cur > maxVal) {
                maxStageCount.update(cur);
            }
        }

        private void clearAllTimers(OnTimerContext ctx) throws Exception {
            Long stageTimer = stageGapTimerTs.value();
            if (stageTimer != null) {
                ctx.timerService().deleteEventTimeTimer(stageTimer);
            }
            Long jobTimer = jobEndTimerTs.value();
            if (jobTimer != null) {
                ctx.timerService().deleteEventTimeTimer(jobTimer);
            }
        }

        private void clearAllState() throws Exception {
            lastSubmitTs.clear();
            currentStageCount.clear();
            maxStageCount.clear();
            stageGapTimerTs.clear();
            jobEndTs.clear();
            jobEndTimerTs.clear();
        }
    }

    private static final class LocalFileSink extends RichSinkFunction<String> {

        private final String outputPath;
        private transient BufferedWriter writer;

        private LocalFileSink(String outputPath) {
            this.outputPath = outputPath;
        }

        @Override
        public void open(Configuration parameters) throws Exception {
            File outFile = new File(outputPath);
            File parent = outFile.getParentFile();
            if (parent != null) {
                parent.mkdirs();
            }
            writer =
                    new BufferedWriter(
                            new OutputStreamWriter(new FileOutputStream(outFile, false), StandardCharsets.UTF_8));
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

    private static final class TaskEventSource implements SourceFunction<TaskEvent> {

        private final String path;
        private volatile boolean running = true;

        private TaskEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<TaskEvent> ctx) throws Exception {
            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(
                                    new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    TaskEvent event = parseTaskEvent(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, event.timestamp);
                        ctx.emitWatermark(new Watermark(event.timestamp));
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

    private static final class JobEventSource implements SourceFunction<JobEvent> {

        private final String path;
        private volatile boolean running = true;

        private JobEventSource(String path) {
            this.path = path;
        }

        @Override
        public void run(SourceContext<JobEvent> ctx) throws Exception {
            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(
                                    new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
                String line;
                while (running && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        continue;
                    }
                    JobEvent event = parseJobEvent(line);
                    synchronized (ctx.getCheckpointLock()) {
                        ctx.collectWithTimestamp(event, event.timestamp);
                        ctx.emitWatermark(new Watermark(event.timestamp));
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

    private static TaskEvent parseTaskEvent(String line) {
        String[] f = line.split(",", -1);
        long timestamp = parseLong(f, 0, 0L);
        String missingInfo = parseString(f, 1);
        long jobId = parseLong(f, 2, 0L);
        int taskIndex = (int) parseLong(f, 3, 0L);
        long machineId = parseLong(f, 4, -1L);
        int eventType = (int) parseLong(f, 5, -1L);
        String user = parseString(f, 6);
        int schedulingClass = (int) parseLong(f, 7, 0L);
        int priority = (int) parseLong(f, 8, 0L);
        double cpuRequest = parseDouble(f, 9, 0.0);
        double ramRequest = parseDouble(f, 10, 0.0);
        double diskRequest = parseDouble(f, 11, 0.0);
        int diffMachine = (int) parseLong(f, 12, 0L);

        return new TaskEvent(
                timestamp,
                missingInfo,
                jobId,
                taskIndex,
                machineId,
                eventType,
                user,
                schedulingClass,
                priority,
                cpuRequest,
                ramRequest,
                diskRequest,
                diffMachine);
    }

    private static JobEvent parseJobEvent(String line) {
        String[] f = line.split(",", -1);
        long timestamp = parseLong(f, 0, 0L);
        String missingInfo = parseString(f, 1);
        long jobId = parseLong(f, 2, 0L);
        int eventType = (int) parseLong(f, 3, -1L);
        String user = parseString(f, 4);
        int schedulingClass = (int) parseLong(f, 5, 0L);
        String jobName = parseString(f, 6);
        String logicalJobName = parseString(f, 7);
        return new JobEvent(timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static long parseLong(String[] fields, int idx, long defaultValue) {
        if (idx >= fields.length) {
            return defaultValue;
        }
        String s = fields[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }

    private static double parseDouble(String[] fields, int idx, double defaultValue) {
        if (idx >= fields.length) {
            return defaultValue;
        }
        String s = fields[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Double.parseDouble(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }

    private static String parseString(String[] fields, int idx) {
        if (idx >= fields.length) {
            return "";
        }
        String s = fields[idx];
        return s == null ? "" : s;
    }
}

THIS_IS_AN_INTENTIONAL_CANARY_SYNTAX_ERROR;
