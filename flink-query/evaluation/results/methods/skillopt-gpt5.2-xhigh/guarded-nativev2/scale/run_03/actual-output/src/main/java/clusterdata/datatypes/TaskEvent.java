package clusterdata.datatypes;

import java.io.Serializable;

/**
 * POJO for a single record from the Google cluster trace task_events table.
 *
 * Only a subset of fields is modeled because the queries in this project only
 * require timestamp/jobId/eventType and sometimes taskIndex.
 */
public class TaskEvent implements Serializable {

    // Task event types (from the trace schema).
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
    public long taskIndex;

    /** Machine ID, or -1 if missing. */
    public long machineId;

    public int eventType;

    // Required for Flink POJO serialization.
    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, long machineId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        // task_events schema (v2.1):
        // 0:time, 1:missing info, 2:job ID, 3:task index, 4:machine ID,
        // 5:event type, ... (remaining columns not needed here)
        String[] parts = line.split(",", -1);
        long ts = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        long taskIndex = Long.parseLong(parts[3]);
        long machineId = parts[4].isEmpty() ? -1L : Long.parseLong(parts[4]);
        int eventType = Integer.parseInt(parts[5]);
        return new TaskEvent(ts, jobId, taskIndex, machineId, eventType);
    }
}
