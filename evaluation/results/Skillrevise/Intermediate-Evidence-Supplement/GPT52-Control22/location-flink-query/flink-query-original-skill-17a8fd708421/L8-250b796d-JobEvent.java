package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a job event record from the Google cluster traces.
 *
 * CSV columns (v2.1):
 * 0: timestamp (microseconds)
 * 1: missing info
 * 2: job id
 * 3: event type
 * ...
 */
public class JobEvent implements Serializable {

    public long timestamp;
    public long jobId;
    public int eventType;

    // Required for Flink POJO serialization
    public JobEvent() {
    }

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long ts = parseLong(parts, 0, -1L);
        long jobId = parseLong(parts, 2, -1L);
        int eventType = (int) parseLong(parts, 3, -1L);
        return new JobEvent(ts, jobId, eventType);
    }

    private static long parseLong(String[] parts, int idx, long defaultVal) {
        if (idx >= parts.length) {
            return defaultVal;
        }
        String v = parts[idx];
        if (v == null || v.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(v);
    }
}
