package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    public static final int EVENT_TYPE_SUBMIT = 0;

    public long timestamp;
    public long jobId;
    public int taskIndex;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, int taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestampMicros = Long.parseLong(parts[0]);
        long timestampMs = timestampMicros / 1000L;
        long jobId = Long.parseLong(parts[2]);
        int taskIndex = parts[3].isEmpty() ? -1 : Integer.parseInt(parts[3]);
        int eventType = Integer.parseInt(parts[5]);
        return new TaskEvent(timestampMs, jobId, taskIndex, eventType);
    }
}
