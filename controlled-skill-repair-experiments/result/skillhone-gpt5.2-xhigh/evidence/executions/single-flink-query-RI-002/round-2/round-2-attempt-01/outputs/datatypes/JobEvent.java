package clusterdata.datatypes;

import java.io.Serializable;

/** Minimal job-event representation for this assignment. */
public class JobEvent implements Serializable {

    /** Job events are aligned with the trace schema. */
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    /** True iff this is the schema's FINISH event (successful completion). */
    public boolean isFinish() {
        return eventType == EVENT_FINISH;
    }

    /** True iff this is any terminal lifecycle event. */
    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL || eventType == EVENT_LOST;
    }

    /**
     * CSV format (v2.1 job_events):
     * time, missing_info, job_id, event_type, ...
     */
    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestamp = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        int eventType = parts[3].isEmpty() ? -1 : Integer.parseInt(parts[3]);
        return new JobEvent(timestamp, jobId, eventType);
    }
}
