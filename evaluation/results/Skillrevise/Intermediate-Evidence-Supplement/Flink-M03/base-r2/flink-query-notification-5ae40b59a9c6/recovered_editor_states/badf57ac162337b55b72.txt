package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        TaskEvent e = new TaskEvent();
        e.timestamp = Long.parseLong(parts[0]);
        e.jobId = Long.parseLong(parts[2]);
        e.taskIndex = parts[3].isEmpty() ? -1 : Long.parseLong(parts[3]);
        e.eventType = Integer.parseInt(parts[5]);
        return e;
    }

    @Override
    public String toString() {
        return "TaskEvent{ts=" + timestamp + ",jobId=" + jobId + ",idx=" + taskIndex + ",type=" + eventType + "}";
    }
}
