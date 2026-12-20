package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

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

    public static TaskEvent fromCsv(String line) {
        String[] fields = line.split(",", -1);
        long timestamp = Long.parseLong(fields[0]);
        long jobId = Long.parseLong(fields[2]);
        int taskIndex = Integer.parseInt(fields[3]);
        int eventType = Integer.parseInt(fields[5]);
        return new TaskEvent(timestamp, jobId, taskIndex, eventType);
    }
}
