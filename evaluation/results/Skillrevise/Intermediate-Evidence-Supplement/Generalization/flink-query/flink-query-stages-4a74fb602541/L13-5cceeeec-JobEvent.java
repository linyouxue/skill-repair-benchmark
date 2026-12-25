package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    private long timestampMicros;
    private long jobId;
    private int eventType;

    public JobEvent() {}

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }
}
