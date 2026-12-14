package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal POJO for Google cluster task_events records.
 *
 * <p>CSV columns (v2.1):
 * <ol>
 *   <li>time (microseconds)</li>
 *   <li>missing info</li>
 *   <li>job ID</li>
 *   <li>task index</li>
 *   <li>machine ID</li>
 *   <li>event type</li>
 *   <li>... (unused)</li>
 * </ol>
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;
    public static final int EVENT_UPDATE_PENDING = 7;
    public static final int EVENT_UPDATE_RUNNING = 8;

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    // Required for Flink POJO.
    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public long getTaskIndex() {
        return taskIndex;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] fields = line.split(",", -1);
        if (fields.length < 6) {
            throw new IllegalArgumentException("Invalid task_events line: " + line);
        }

        long ts = Long.parseLong(fields[0]);
        long jobId = Long.parseLong(fields[2]);
        long taskIndex = Long.parseLong(fields[3]);
        int eventType = Integer.parseInt(fields[5]);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }
}
