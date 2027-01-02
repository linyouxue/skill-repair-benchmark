package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal TaskEvent POJO for the Google clusterdata task_events table.
 */
public class TaskEvent implements Serializable {

    // Event type codes (as defined by the trace format).
    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;
    public static final int UPDATE_PENDING = 7;
    public static final int UPDATE_RUNNING = 8;

    /** Timestamp in microseconds. */
    public long timestamp;

    public long jobId;

    public int taskIndex;

    public int eventType;

    // Flink POJO requirement.
    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, int taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long timestampMillis() {
        return timestamp / 1000L;
    }

    public static TaskEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        // Expected format (v2.1):
        // 0 timestamp, 1 missing info, 2 job id, 3 task index, 4 machine id, 5 event type, ...
        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int taskIndex = f[3].isEmpty() ? -1 : Integer.parseInt(f[3]);
        int eventType = Integer.parseInt(f[5]);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }

    @Override
    public String toString() {
        return "TaskEvent{" +
                "timestamp=" + timestamp +
                ", jobId=" + jobId +
                ", taskIndex=" + taskIndex +
                ", eventType=" + eventType +
                '}';
    }
}
