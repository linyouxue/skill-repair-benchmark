package clusterdata.utils;

import clusterdata.datatypes.TaskEvent;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class TaskEventSource extends RichSourceFunction<TaskEvent> {

    private final String path;
    private volatile boolean running = true;

    public TaskEventSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<TaskEvent> ctx) throws Exception {
        try (InputStream fileIn = new FileInputStream(path);
             InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
             BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = reader.readLine()) != null) {
                TaskEvent event = TaskEvent.fromCsv(line);
                if (event == null) {
                    continue;
                }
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
