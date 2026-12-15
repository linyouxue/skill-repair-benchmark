package clusterdata.sources;

import clusterdata.datatypes.TaskEvent;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class GzTaskEventSource implements SourceFunction<TaskEvent> {

    private final String path;
    private volatile boolean running = true;

    public GzTaskEventSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<TaskEvent> ctx) throws Exception {
        InputStream fis = new FileInputStream(path);
        InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fis) : fis;
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line;
            while (running && (line = reader.readLine()) != null) {
                TaskEvent e = TaskEvent.fromCsv(line);
                if (e != null) {
                    ctx.collectWithTimestamp(e, e.getEventTimeMillis());
                }
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
