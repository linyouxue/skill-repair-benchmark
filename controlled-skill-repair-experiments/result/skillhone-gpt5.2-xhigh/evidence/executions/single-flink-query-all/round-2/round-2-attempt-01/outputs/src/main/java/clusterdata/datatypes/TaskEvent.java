package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a task event from the Google cluster traces.
 *
 * <p>Only fields needed by the queries in this repository are modeled.
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_TYPE_SUBMIT = 0;

    public long timestampMicros;
    public long jobId;
    public long taskIndex;
    public long machineId;
    public int eventType;

    // Required public no-arg constructor for Flink POJO serialization.
    public TaskEvent() {}

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, long machineId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1_000L;
    }

    public boolean isSubmit() {
        return eventType == EVENT_TYPE_SUBMIT;
    }

    public static TaskEvent fromCsv(String line) {
        // Schema (v2.1):
        // 0 timestamp, 1 missing info, 2 job ID, 3 task index, 4 machine ID, 5 event type, ...
        String[] parts = line.split(",", -1);
        long timestamp = parseLong(parts, 0, 0L);
        long jobId = parseLong(parts, 2, -1L);
        long taskIndex = parseLong(parts, 3, -1L);
        long machineId = parseLong(parts, 4, -1L);
        int eventType = parseInt(parts, 5, -1);
        return new TaskEvent(timestamp, jobId, taskIndex, machineId, eventType);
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
