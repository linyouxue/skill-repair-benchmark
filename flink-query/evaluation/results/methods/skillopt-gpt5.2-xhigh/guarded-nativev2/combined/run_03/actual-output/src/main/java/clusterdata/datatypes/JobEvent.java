package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a job event record from the Google cluster traces.
 */
public class JobEvent implements Serializable {

    /** Event time in microseconds. */
    public long timestamp;

    public long jobId;

    /** Job event type numeric code. */
    public int eventType;

    // Required for Flink POJO.
    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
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

    public boolean isTerminalEvent() {
        // The trace uses the same event type codes for jobs and tasks.
        // Terminal states include FAIL(3), FINISH(4), KILL(5), LOST(6).
        return eventType == 3 || eventType == 4 || eventType == 5 || eventType == 6;
    }

    public static JobEvent fromString(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        // job_events schema (v2.1) has 8 columns.
        // We only need: timestamp (0), jobId (2), eventType (3).
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        try {
            long ts = Long.parseLong(parts[0]);
            long jobId = Long.parseLong(parts[2]);
            int eventType = Integer.parseInt(parts[3]);
            return new JobEvent(ts, jobId, eventType);
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
