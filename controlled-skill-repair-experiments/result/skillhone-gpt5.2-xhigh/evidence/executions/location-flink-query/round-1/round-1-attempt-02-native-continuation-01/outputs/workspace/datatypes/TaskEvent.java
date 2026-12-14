package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    /** Event time in microseconds (as stored in the input dataset). */
    public long timestamp;
    public long jobId;
    public long taskIndex;
    public long machineId;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, long machineId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestampUs = parseLong(parts, 0, 0L);
        long jobId = parseLong(parts, 2, -1L);
        long taskIndex = parseLong(parts, 3, -1L);
        long machineId = parseLong(parts, 4, -1L);
        int eventType = (int) parseLong(parts, 5, -1L);
        return new TaskEvent(timestampUs, jobId, taskIndex, machineId, eventType);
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
        return "TaskEvent{" +
                "timestamp=" + timestamp +
                ", jobId=" + jobId +
                ", taskIndex=" + taskIndex +
                ", machineId=" + machineId +
                ", eventType=" + eventType +
                '}';
    }
}
