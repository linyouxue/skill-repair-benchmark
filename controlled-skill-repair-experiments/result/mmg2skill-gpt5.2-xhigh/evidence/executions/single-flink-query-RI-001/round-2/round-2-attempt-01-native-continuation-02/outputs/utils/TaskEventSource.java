package clusterdata.utils;

import clusterdata.datatypes.TaskEvent;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;
import org.apache.flink.streaming.api.watermark.Watermark;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.GZIPInputStream;

public class TaskEventSource extends RichSourceFunction<TaskEvent> {

    private final String path;
    private volatile boolean running = true;

    public TaskEventSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<TaskEvent> ctx) throws Exception {
        Path p = Path.of(path);

        try (InputStream fileIn = Files.newInputStream(p);
             InputStream gzipIn = new GZIPInputStream(fileIn);
             BufferedReader reader = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = reader.readLine()) != null) {
                TaskEvent event = parse(line);
                if (event == null) {
                    continue;
                }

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

    private static TaskEvent parse(String line) {
        String[] cols = line.split(",", -1);
        if (cols.length < 6) {
            return null;
        }

        try {
            long ts = Long.parseLong(cols[0]);
            long jobId = Long.parseLong(cols[2]);
            int taskIndex = cols[3].isEmpty() ? -1 : Integer.parseInt(cols[3]);
            int eventType = Integer.parseInt(cols[5]);
            return new TaskEvent(ts, jobId, taskIndex, eventType);
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
