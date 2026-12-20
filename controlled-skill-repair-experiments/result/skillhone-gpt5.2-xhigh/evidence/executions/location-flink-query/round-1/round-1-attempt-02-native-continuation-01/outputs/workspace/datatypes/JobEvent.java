package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    /** Event time in microseconds (as stored in the input dataset). */
    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestampUs = parseLong(parts, 0, 0L);
        long jobId = parseLong(parts, 2, -1L);
        int eventType = (int) parseLong(parts, 3, -1L);
        return new JobEvent(timestampUs, jobId, eventType);
    }

    private static long parseLong(String[] parts, int idx, long defaultValue) {
        if (idx < 0 || idx >= parts.length) {
            return defaultValue;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    @Override
    public String toString() {
        return "JobEvent{" +
                "timestamp=" + timestamp +
                ", jobId=" + jobId +
                ", eventType=" + eventType +
                '}';
    }
}
