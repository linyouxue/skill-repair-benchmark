package clusterdata.utils;

import org.apache.flink.core.fs.FSDataInputStream;
import org.apache.flink.core.fs.Path;
import org.apache.flink.streaming.api.functions.source.RichSourceFunction;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.function.Function;
import java.util.zip.GZIPInputStream;

public class GzipCsvSource<T> extends RichSourceFunction<T> {

    private final String inputPath;
    private final Function<String, T> parser;
    private volatile boolean running = true;

    public GzipCsvSource(String inputPath, Function<String, T> parser) {
        this.inputPath = inputPath;
        this.parser = parser;
    }

    @Override
    public void run(SourceContext<T> ctx) throws Exception {
        Path path = new Path(inputPath);
        try (FSDataInputStream fsIn = path.getFileSystem().open(path);
             InputStream in = inputPath.endsWith(".gz") ? new GZIPInputStream(fsIn) : fsIn;
             BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {

            String line;
            while (running && (line = br.readLine()) != null) {
                if (line.isEmpty()) {
                    continue;
                }
                T parsed = parser.apply(line);
                synchronized (ctx.getCheckpointLock()) {
                    ctx.collect(parsed);
                }
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
