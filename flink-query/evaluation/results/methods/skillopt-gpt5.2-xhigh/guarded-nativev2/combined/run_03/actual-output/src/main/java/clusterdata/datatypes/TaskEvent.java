package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a task event record from the Google cluster traces.
 *
 * <p>Only the fields required for this assignment are modeled.
 */
public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

    /** Event time in microseconds. */
    public long timestamp;

    public long jobId;

    public long taskIndex;

    /** Task event type numeric code. */
    public int eventType;

    // Required for Flink POJO.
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

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromString(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        // task_events schema (v2.1) has 13 columns.
        // We only need: timestamp (0), jobId (2), taskIndex (3), eventType (5).
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        try {
            long ts = Long.parseLong(parts[0]);
            long jobId = Long.parseLong(parts[2]);
            long taskIndex = Long.parseLong(parts[3]);
            int eventType = Integer.parseInt(parts[5]);
            return new TaskEvent(ts, jobId, taskIndex, eventType);
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
