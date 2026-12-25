package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a task event record from the Google cluster traces.
 *
 * Columns used:
 * 0: timestamp (microseconds)
 * 2: job id
 * 3: task index
 * 5: event type
 */
public class TaskEvent implements Serializable {

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    // Flink POJO requirement
    public TaskEvent() {
    }

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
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
