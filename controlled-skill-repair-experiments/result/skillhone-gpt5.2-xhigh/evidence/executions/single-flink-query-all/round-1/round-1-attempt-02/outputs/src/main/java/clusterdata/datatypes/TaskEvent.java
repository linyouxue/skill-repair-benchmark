package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    // Timestamp in milliseconds (source data is microseconds).
    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    // Required for Flink POJO.
    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        long tsMicros = parseLong(parts[0], -1);
        if (tsMicros < 0) {
            return null;
        }

        long jobId = parseLong(parts[2], -1);
        if (jobId < 0) {
            return null;
        }

        long taskIndex = parseLong(parts[3], -1);
        int eventType = (int) parseLong(parts[5], -1);
        if (eventType < 0) {
            return null;
        }

        long tsMillis = tsMicros / 1000L;
        return new TaskEvent(tsMillis, jobId, taskIndex, eventType);
    }

    private static long parseLong(String s, long defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultVal;
        }
    }
}
