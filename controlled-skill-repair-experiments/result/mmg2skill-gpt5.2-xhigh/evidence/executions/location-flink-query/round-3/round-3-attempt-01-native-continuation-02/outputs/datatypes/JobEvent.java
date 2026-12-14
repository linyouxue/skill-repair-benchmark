package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;

    /** Timestamp in milliseconds since the trace start (input is microseconds). */
    public long timestamp;
    public long jobId;
    public int eventType;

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

    public boolean isTerminal() {
        return eventType == FINISH;
    }

    /**
     * Parse a single CSV line of the job_events table (v2.1).
     * Expected columns: time, missing info, job id, event type, ...
     */
    public static JobEvent fromCsv(String line) {
        String trimmed = line == null ? "" : line.trim();
        if (trimmed.isEmpty()) {
            return null;
        }

        String[] parts = trimmed.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        long timestampMs = Long.parseLong(parts[0]) / 1000L;
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[3]);

        return new JobEvent(timestampMs, jobId, eventType);
    }
}
