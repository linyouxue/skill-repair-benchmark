package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

    /** Timestamp in milliseconds since the trace start (input is microseconds). */
    public long timestamp;
    public long jobId;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isSubmit() {
        return eventType == SUBMIT;
    }

    /**
     * Parse a single CSV line of the task_events table (v2.1).
     * Expected columns: time, missing info, job id, task index, machine id, event type, ...
     */
    public static TaskEvent fromCsv(String line) {
        String trimmed = line == null ? "" : line.trim();
        if (trimmed.isEmpty()) {
            return null;
        }

        String[] parts = trimmed.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        long timestampMs = Long.parseLong(parts[0]) / 1000L;
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[5]);

        return new TaskEvent(timestampMs, jobId, eventType);
    }
}
