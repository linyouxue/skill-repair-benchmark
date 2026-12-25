package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    // Google cluster traces: timestamp is in microseconds.
    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    // Task event types (v2.1)
    public static final int SUBMIT = 0;

    public TaskEvent() {}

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

    public static TaskEvent fromCsvLine(String line) {
        // task_events schema (v2.1):
        // 0 time (us), 1 missing info, 2 job ID, 3 task index, 4 machine ID,
        // 5 event type, ...
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: " + line);
        }

        long ts = parseLong(parts[0]);
        long jobId = parseLong(parts[2]);
        long taskIndex = parts[3].isEmpty() ? -1L : parseLong(parts[3]);
        int eventType = (int) parseLong(parts[5]);

        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) {
            return 0L;
        }
        return Long.parseLong(s);
    }
}
