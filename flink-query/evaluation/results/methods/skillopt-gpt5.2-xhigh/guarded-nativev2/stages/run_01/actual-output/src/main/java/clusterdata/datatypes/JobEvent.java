package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a Google cluster trace job event.
 *
 * <p>The trace timestamps are microseconds; this class also exposes the derived
 * millisecond timestamp via {@link #timestamp} for Flink event-time operations.
 */
public class JobEvent implements Serializable {

    /** Milliseconds (derived from {@link #timestampMicros}). */
    public long timestamp;

    /** Original trace timestamp in microseconds. */
    public long timestampMicros;

    public long jobId;
    public int eventType;

    // Required by Flink POJO serializer.
    public JobEvent() {}

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.timestamp = timestampMicros / 1000L;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }

        long tsMicros = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(tsMicros, jobId, eventType);
    }
}
