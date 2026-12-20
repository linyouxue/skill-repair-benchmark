package clusterdata.utils;

import clusterdata.datatypes.JobEvent;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.zip.GZIPInputStream;

public class JobEventSource implements SourceFunction<JobEvent> {

    private final String path;
    private volatile boolean running = true;

    public JobEventSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<JobEvent> ctx) throws Exception {
        try (InputStream fileIn = Files.newInputStream(Paths.get(path));
                GZIPInputStream gzipIn = new GZIPInputStream(fileIn);
                BufferedReader reader = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {
            String line;
            while (running && (line = reader.readLine()) != null) {
                if (line.isEmpty()) {
                    continue;
                }
                JobEvent event = JobEvent.fromCsv(line);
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
