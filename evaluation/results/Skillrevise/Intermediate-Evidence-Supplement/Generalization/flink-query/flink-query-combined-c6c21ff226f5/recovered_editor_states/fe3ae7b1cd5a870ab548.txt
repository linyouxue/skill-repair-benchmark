package clusterdata.utils;

import org.apache.flink.streaming.api.functions.source.RichSourceFunction;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.zip.GZIPInputStream;

public abstract class GzipCsvSource<T> extends RichSourceFunction<T> {

    private final String path;
    private volatile boolean running = true;

    public GzipCsvSource(String path) {
        this.path = path;
    }

    protected abstract T parseLine(String line);

    @Override
    public void run(SourceContext<T> ctx) throws Exception {
        try (
                GZIPInputStream gzip = new GZIPInputStream(new java.io.FileInputStream(path));
                InputStreamReader isr = new InputStreamReader(gzip, StandardCharsets.UTF_8);
                BufferedReader br = new BufferedReader(isr)
        ) {
            String line;
            while (running && (line = br.readLine()) != null) {
                if (line.isEmpty()) {
                    continue;
                }
                ctx.collect(parseLine(line));
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
