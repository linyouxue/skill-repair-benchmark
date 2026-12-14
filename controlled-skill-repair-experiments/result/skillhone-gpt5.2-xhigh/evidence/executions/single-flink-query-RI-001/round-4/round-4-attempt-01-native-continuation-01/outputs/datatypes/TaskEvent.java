package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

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

    public long getTimestampMillis() {
        return timestamp / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isSubmit() {
        return eventType == SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        if (line == null) {
            return null;
        }
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            return null;
        }
        if (f[0].isEmpty() || f[2].isEmpty() || f[5].isEmpty()) {
            return null;
        }

        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        long taskIndex = f[3].isEmpty() ? -1L : Long.parseLong(f[3]);
        int eventType = Integer.parseInt(f[5]);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }
}
