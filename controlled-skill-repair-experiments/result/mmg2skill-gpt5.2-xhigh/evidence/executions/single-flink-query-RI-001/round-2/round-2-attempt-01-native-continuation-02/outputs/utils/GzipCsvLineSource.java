package clusterdata.utils;

import org.apache.flink.streaming.api.functions.source.RichSourceFunction;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.GZIPInputStream;

public class GzipCsvLineSource extends RichSourceFunction<String> {

    private final String path;
    private transient volatile boolean running = true;

    public GzipCsvLineSource(String path) {
        this.path = path;
    }

    @Override
    public void run(SourceContext<String> ctx) throws Exception {
        Path p = Path.of(path);
        try (InputStream fileIn = Files.newInputStream(p);
             InputStream gzipIn = new GZIPInputStream(fileIn);
             BufferedReader reader = new BufferedReader(new InputStreamReader(gzipIn, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = reader.readLine()) != null) {
                ctx.collect(line);
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
