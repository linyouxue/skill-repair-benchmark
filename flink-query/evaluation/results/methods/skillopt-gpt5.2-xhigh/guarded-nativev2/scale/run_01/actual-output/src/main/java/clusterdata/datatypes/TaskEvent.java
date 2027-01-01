package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal task-events record.
 *
 * <p>The original Google cluster trace schema includes many more columns. For this query we only
 * need timestamp, jobId, taskIndex, and eventType.
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestampMicros;
    public long jobId;
    public long taskIndex;
    public int eventType;

    // Flink POJO requires a public no-arg constructor.
    public TaskEvent() {}

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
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
