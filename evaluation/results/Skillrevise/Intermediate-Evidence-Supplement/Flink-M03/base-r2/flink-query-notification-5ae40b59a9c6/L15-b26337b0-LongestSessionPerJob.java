package clusterdata.query;

import clusterdata.datatypes.JobEvent;
import clusterdata.datatypes.TaskEvent;
import clusterdata.utils.AppBase;
import clusterdata.utils.GzipJobEventSource;
import clusterdata.utils.GzipTaskEventSource;
import org.apache.flink.api.common.RuntimeExecutionMode;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.api.java.functions.KeySelector;
import org.apache.flink.api.java.tuple.Tuple2;
import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.configuration.CoreOptions;
import org.apache.flink.connector.file.sink.FileSink;
import org.apache.flink.core.fs.Path;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.sink.SinkFunction;
import org.apache.flink.streaming.api.functions.sink.filesystem.rollingpolicies.OnCheckpointRollingPolicy;
import org.apache.flink.streaming.api.functions.source.SourceFunction;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.EventTimeSessionWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

import java.io.BufferedWriter;
import java.io.FileWriter;
import java.util.HashMap;
import java.util.Map;

public class LongestSessionPerJob extends AppBase {

    public static void main(String[] args) throws Exception {

        ParameterTool params = ParameterTool.fromArgs(args);
        String taskInput = params.get("task_input", null);
        String jobInput = params.get("job_input", null);
        String outputPath = params.get("output", null);
        System.out.println("task_input  " + taskInput);
        System.out.println("job_input  " + jobInput);
        System.out.println("output  " + outputPath);
        final int sesssize = params.getInt("sesssize", 600);

        StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
        env.setRuntimeMode(RuntimeExecutionMode.BATCH);
        env.setParallelism(1);

        SourceFunction<TaskEvent> taskSource = taskSourceOrTest(new GzipTaskEventSource(taskInput));
        SourceFunction<JobEvent> jobSource = jobSourceOrTest(new GzipJobEventSource(jobInput));

        DataStream<TaskEvent> tasks = env.addSource(taskSource)
                .returns(TaskEvent.class)
                .filter(t -> t.eventType == 0)
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
                                .withTimestampAssigner((t, ts) -> t.timestamp / 1000L));

        DataStream<Tuple2<Long, Long>> sessionCounts = tasks
                .keyBy((KeySelector<TaskEvent, Long>) t -> t.jobId)
                .window(EventTimeSessionWindows.withGap(Time.seconds(sesssize)))
                .aggregate(new CountAgg(), new EmitJobCount());

        DataStream<Tuple2<Long, Long>> maxPerJob = sessionCounts
                .keyBy((KeySelector<Tuple2<Long, Long>, Long>) t -> t.f0)
                .maxBy(1);

        SinkFunction<?> maybeTestSink = sinkOrTest(null);
        if (maybeTestSink != null) {
            @SuppressWarnings({"unchecked", "rawtypes"})
            SinkFunction<Tuple2<Long, Long>> testSink = (SinkFunction) maybeTestSink;
            maxPerJob.addSink(testSink);
        } else {
            maxPerJob.addSink(new FileWriterSink(outputPath));
        }

        env.execute("LongestSessionPerJob");
    }

    public static class CountAgg implements AggregateFunction<TaskEvent, Long, Long> {
        @Override public Long createAccumulator() { return 0L; }
        @Override public Long add(TaskEvent value, Long acc) { return acc + 1L; }
        @Override public Long getResult(Long acc) { return acc; }
        @Override public Long merge(Long a, Long b) { return a + b; }
    }

    public static class EmitJobCount
            extends ProcessWindowFunction<Long, Tuple2<Long, Long>, Long, TimeWindow> {
        @Override
        public void process(Long jobId, Context context, Iterable<Long> counts, Collector<Tuple2<Long, Long>> out) {
            long c = counts.iterator().next();
            out.collect(new Tuple2<>(jobId, c));
        }
    }

    public static class FileWriterSink implements SinkFunction<Tuple2<Long, Long>> {
        private final String path;
        private transient BufferedWriter writer;
        private transient Map<Long, Long> latest;

        public FileWriterSink(String path) { this.path = path; }

        @Override
        public synchronized void invoke(Tuple2<Long, Long> value, Context context) throws Exception {
            if (writer == null) {
                writer = new BufferedWriter(new FileWriter(path));
            }
            writer.write("(" + value.f0 + "," + value.f1 + ")");
            writer.newLine();
            writer.flush();
        }

        @Override
        public void finish() throws Exception {
            if (writer != null) {
                writer.flush();
                writer.close();
            }
        }
    }
}
