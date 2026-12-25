package clusterdata.utils;

import clusterdata.datatypes.TaskEvent;
import org.apache.flink.core.fs.FSDataInputStream;
import org.apache.flink.core.fs.Path;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class TaskEventSource extends RichSourceFunction<TaskEvent> {

    private final String inputPath;
    private volatile boolean running = true;

    public TaskEventSource(String inputPath) {
        this.inputPath = inputPath;
    }

    @Override
    public void run(SourceContext<TaskEvent> ctx) throws Exception {
        Path path = new Path(inputPath);
        long lastWm = Long.MIN_VALUE;

        try (FSDataInputStream fsIn = path.getFileSystem().open(path);
             InputStream in = inputPath.endsWith(".gz") ? new GZIPInputStream(fsIn) : fsIn;
             BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = br.readLine()) != null) {
                if (line.isEmpty()) {
                    continue;
                }

                TaskEvent event = TaskEvent.fromCsv(line);
                long tsMs = event.timestampUs / 1000L;

                synchronized (ctx.getCheckpointLock()) {
                    ctx.collectWithTimestamp(event, tsMs);
                    if (tsMs >= lastWm) {
                        ctx.emitWatermark(new Watermark(tsMs));
                        lastWm = tsMs;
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
