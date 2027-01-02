package clusterdata.datatypes;

import java.io.Serializable;

/**
 * POJO for a single record from the Google cluster trace job_events table.
 */
public class JobEvent implements Serializable {

    // Job event types (from the trace schema).
    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;

    /** Timestamp in microseconds. */
    public long timestamp;

    public long jobId;

    public int eventType;

    // Required for Flink POJO serialization.
    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        return eventType == FINISH || eventType == FAIL || eventType == KILL || eventType == LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        // job_events schema (v2.1):
        // 0:time, 1:missing info, 2:job ID, 3:event type, ... (remaining columns not needed)
        String[] parts = line.split(",", -1);
        long ts = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
