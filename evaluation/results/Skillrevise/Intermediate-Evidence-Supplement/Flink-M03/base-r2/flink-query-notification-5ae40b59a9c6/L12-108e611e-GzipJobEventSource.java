package clusterdata.utils;

import clusterdata.datatypes.JobEvent;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class GzipJobEventSource implements SourceFunction<JobEvent> {
    private final String path;
    private volatile boolean running = true;

    public GzipJobEventSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<JobEvent> ctx) throws Exception {
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(new GZIPInputStream(new FileInputStream(path)), StandardCharsets.UTF_8))) {
            String line;
            while (running && (line = r.readLine()) != null) {
                if (line.isEmpty()) continue;
                try {
                    JobEvent e = JobEvent.fromCsv(line);
                    ctx.collectWithTimestamp(e, e.timestamp / 1000L);
                } catch (Exception ex) {
                    // skip bad lines
                }
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
