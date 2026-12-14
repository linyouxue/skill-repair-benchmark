package clusterdata.utils;

import clusterdata.datatypes.TaskEvent;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public class GzipTaskEventSource implements SourceFunction<TaskEvent> {
    private final String path;
    private volatile boolean running = true;

    public GzipTaskEventSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<TaskEvent> ctx) throws Exception {
        try (InputStream fileIn = new FileInputStream(path);
                InputStream in = path.endsWith(".gz") ? new GZIPInputStream(fileIn) : fileIn;
                BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) {
                    continue;
                }
                ctx.collect(TaskEvent.fromCsvLine(line));
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
