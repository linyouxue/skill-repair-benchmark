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

    /** Timestamp in microseconds (as in the trace files). */
    public long timestampUs;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestampUs, long jobId, int eventType) {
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

    public boolean isTerminal() {
        return eventType == FAIL || eventType == FINISH || eventType == KILL || eventType == LOST;
    }

    /**
     * Parses a single job_events CSV row (Google cluster-data traces, v2.1).
     * We only keep the columns needed for this assignment.
     */
    public static JobEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        // job_events schema (v2.1) starts with:
        // 0: timestamp (microseconds), 1: missing info, 2: job ID, 3: event type
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        try {
            long timestampUs = Long.parseLong(parts[0]);
            long jobId = Long.parseLong(parts[2]);
            int eventType = Integer.parseInt(parts[3]);
            return new JobEvent(timestampUs, jobId, eventType);
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
