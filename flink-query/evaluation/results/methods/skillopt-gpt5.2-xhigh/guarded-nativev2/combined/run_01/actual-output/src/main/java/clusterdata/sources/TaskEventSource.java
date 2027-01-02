package clusterdata.sources;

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
        if (path == null) {
            throw new IllegalArgumentException("task_input must be provided");
        }

        InputStream is = new FileInputStream(path);
        if (path.endsWith(".gz")) {
            is = new GZIPInputStream(is);
        }

        try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
            String line;
            while (running && (line = br.readLine()) != null) {
                if (line.isEmpty()) {
                    continue;
                }
                TaskEvent e = TaskEvent.fromCsvLine(line);
                if (e == null) {
                    continue;
                }
                synchronized (ctx.getCheckpointLock()) {
                    ctx.collect(e);
                }
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
