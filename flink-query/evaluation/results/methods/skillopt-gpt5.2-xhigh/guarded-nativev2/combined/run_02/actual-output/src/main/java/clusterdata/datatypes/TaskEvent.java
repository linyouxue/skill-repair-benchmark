package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long getTimestamp() {
        return timestamp;
    }

    public long getTimestampMs() {
        return timestamp / 1000L;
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

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        long timestamp = 0L;
        long jobId = 0L;
        long taskIndex = 0L;
        int eventType = 0;

        int start = 0;
        int field = 0;
        int len = line.length();
        for (int i = 0; i <= len; i++) {
            boolean end = (i == len) || line.charAt(i) == ',';
            if (!end) {
                continue;
            }
            String token = line.substring(start, i);
            switch (field) {
                case 0:
                    if (!token.isEmpty()) {
                        timestamp = Long.parseLong(token);
                    }
                    break;
                case 2:
                    if (!token.isEmpty()) {
                        jobId = Long.parseLong(token);
                    }
                    break;
                case 3:
                    if (!token.isEmpty()) {
                        taskIndex = Long.parseLong(token);
                    }
                    break;
                case 5:
                    if (!token.isEmpty()) {
                        eventType = Integer.parseInt(token);
                    }
                    return new TaskEvent(timestamp, jobId, taskIndex, eventType);
                default:
                    break;
            }

            field++;
            start = i + 1;
        }

        return new TaskEvent(timestamp, jobId, taskIndex, eventType);
    }

    @Override
    public String toString() {
        return "TaskEvent{timestamp=" + timestamp + ", jobId=" + jobId + ", taskIndex=" + taskIndex + ", eventType=" + eventType + '}';
    }
}
