package clusterdata.utils;

import clusterdata.datatypes.TaskEvent;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

/**
 * Reads a single gzipped CSV file of task events and emits one
 * {@link TaskEvent} per non-empty line. Lines are already time-ordered in
 * the Google ClusterData trace files.
 */
public class TaskEventGzSource implements SourceFunction<TaskEvent> {

    private final String path;
    private volatile boolean running = true;

    public TaskEventGzSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<TaskEvent> ctx) throws Exception {
        try (InputStream fis = new FileInputStream(path);
             GZIPInputStream gis = new GZIPInputStream(fis);
             BufferedReader reader = new BufferedReader(
                     new InputStreamReader(gis, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = reader.readLine()) != null) {
                if (line.isEmpty()) continue;
                TaskEvent event = TaskEvent.fromCsv(line);
                ctx.collectWithTimestamp(event, event.time);
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
