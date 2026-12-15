package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public long timestampUs;
    public long timestampMs;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestampUs, long jobId, int eventType) {
        this.timestampUs = timestampUs;
        this.timestampMs = timestampUs / 1000L;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        return eventType == 3 || eventType == 4 || eventType == 5 || eventType == 6;
    }
}
