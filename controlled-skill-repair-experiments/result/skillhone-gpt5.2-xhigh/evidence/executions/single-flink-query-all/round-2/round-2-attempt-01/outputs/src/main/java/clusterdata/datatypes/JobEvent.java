package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a job event from the Google cluster traces.
 */
public class JobEvent implements Serializable {

    public static final int EVENT_TYPE_SUBMIT = 0;
    public static final int EVENT_TYPE_SCHEDULE = 1;
    public static final int EVENT_TYPE_FAIL = 3;
    public static final int EVENT_TYPE_FINISH = 4;
    public static final int EVENT_TYPE_KILL = 5;
    public static final int EVENT_TYPE_LOST = 6;

    public long timestampMicros;
    public long jobId;
    public int eventType;

    // Required public no-arg constructor for Flink POJO serialization.
    public JobEvent() {}

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1_000L;
    }

    public boolean isTerminal() {
        return eventType == EVENT_TYPE_FAIL
                || eventType == EVENT_TYPE_FINISH
                || eventType == EVENT_TYPE_KILL
                || eventType == EVENT_TYPE_LOST;
    }

    public static JobEvent fromCsv(String line) {
        // Schema (v2.1):
        // 0 timestamp, 1 missing info, 2 job ID, 3 event type, ...
        String[] parts = line.split(",", -1);
        long timestamp = parseLong(parts, 0, 0L);
        long jobId = parseLong(parts, 2, -1L);
        int eventType = parseInt(parts, 3, -1);
        return new JobEvent(timestamp, jobId, eventType);
    }

    private static long parseLong(String[] parts, int idx, long defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String v = parts[idx];
        if (v == null || v.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(v);
    }

    private static int parseInt(String[] parts, int idx, int defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String v = parts[idx];
        if (v == null || v.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(v);
    }
}
