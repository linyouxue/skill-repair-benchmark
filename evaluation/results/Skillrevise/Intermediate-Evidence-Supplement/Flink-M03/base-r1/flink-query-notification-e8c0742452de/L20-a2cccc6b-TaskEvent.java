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

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public long getTaskIndex() {
        return taskIndex;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        long taskIndex = f[3].isEmpty() ? -1L : Long.parseLong(f[3]);
        int eventType = Integer.parseInt(f[5]);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }

    @Override
    public String toString() {
        return "TaskEvent{ts=" + timestamp + ", jobId=" + jobId
                + ", taskIndex=" + taskIndex + ", eventType=" + eventType + "}";
    }
}
