package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    public static final int EVENT_SUBMIT = 0;

    public long timestampUs;
    public long timestampMs;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampUs, long jobId, long taskIndex, int eventType) {
        this.timestampUs = timestampUs;
        this.timestampMs = timestampUs / 1000L;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }
}
