package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal job-events record.
 */
public class JobEvent implements Serializable {

    public long timestampMicros;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long timestampMillis() {
        return timestampMicros / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }
}
