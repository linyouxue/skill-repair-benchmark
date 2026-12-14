package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

    /** Timestamp in microseconds (as in the trace files). */
    public long timestampUs;
    public long jobId;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampUs, long jobId, int eventType) {
        this.timestampUs = timestampUs;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestampUs() {
        return timestampUs;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    /**
     * Parses a single task_events CSV row (Google cluster-data traces, v2.1).
     * We only keep the columns needed for this assignment.
     */
    public static TaskEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        // task_events schema (v2.1) starts with:
        // 0: timestamp (microseconds), 1: missing info, 2: job ID, 5: event type
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        try {
            long timestampUs = Long.parseLong(parts[0]);
            long jobId = Long.parseLong(parts[2]);
            int eventType = Integer.parseInt(parts[5]);
            return new TaskEvent(timestampUs, jobId, eventType);
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
