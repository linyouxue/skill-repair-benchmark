package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a task event record from the Google cluster traces.
 *
 * CSV columns (v2.1):
 * 0: timestamp (microseconds)
 * 1: missing info
 * 2: job id
 * 3: task index
 * 4: machine id
 * 5: event type
 * ...
 */
public class TaskEvent implements Serializable {

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    // Required for Flink POJO serialization
    public TaskEvent() {
    }

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        // Keep empty columns (",,")
        String[] parts = line.split(",", -1);
        long ts = parseLong(parts, 0, -1L);
        long jobId = parseLong(parts, 2, -1L);
        long taskIndex = parseLong(parts, 3, -1L);
        int eventType = (int) parseLong(parts, 5, -1L);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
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
