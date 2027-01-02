package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

    public long timestamp;
    public long jobId;
    public int taskIndex;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestamp, long jobId, int taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getTaskIndex() {
        return taskIndex;
    }

    public int getEventType() {
        return eventType;
    }

    /**
     * Expected columns (0-indexed):
     * 0 time, 2 job id, 3 task index, 5 event type.
     */
    public static TaskEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] fields = line.split(",", -1);
        if (fields.length < 6) {
            return null;
        }

        long ts = parseLong(fields[0], -1L);
        long jobId = parseLong(fields[2], -1L);
        int taskIndex = (int) parseLong(fields[3], -1L);
        int eventType = (int) parseLong(fields[5], -1L);

        if (ts < 0 || jobId < 0 || eventType < 0) {
            return null;
        }

        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }

    @Override
    public String toString() {
        return "TaskEvent{" +
                "timestamp=" + timestamp +
                ", jobId=" + jobId +
                ", taskIndex=" + taskIndex +
                ", eventType=" + eventType +
                '}';
    }
}
