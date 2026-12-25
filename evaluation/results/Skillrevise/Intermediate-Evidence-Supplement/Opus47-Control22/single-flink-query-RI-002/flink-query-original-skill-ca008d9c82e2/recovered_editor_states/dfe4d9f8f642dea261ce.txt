package clusterdata.utils;

import clusterdata.datatypes.JobEvent;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

/**
 * Reads a single gzipped CSV file of job events and emits one
 * {@link JobEvent} per non-empty line.
 */
public class JobEventGzSource implements SourceFunction<JobEvent> {

    private final String path;
    private volatile boolean running = true;

    public JobEventGzSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<JobEvent> ctx) throws Exception {
        try (InputStream fis = new FileInputStream(path);
             GZIPInputStream gis = new GZIPInputStream(fis);
             BufferedReader reader = new BufferedReader(
                     new InputStreamReader(gis, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = reader.readLine()) != null) {
                if (line.isEmpty()) continue;
                JobEvent event = JobEvent.fromCsv(line);
                ctx.collectWithTimestamp(event, event.time);
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
