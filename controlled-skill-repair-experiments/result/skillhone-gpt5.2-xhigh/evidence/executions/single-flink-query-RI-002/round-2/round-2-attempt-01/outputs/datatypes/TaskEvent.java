package clusterdata.datatypes;

import java.io.Serializable;

/** Minimal task-event representation for this assignment. */
public class TaskEvent implements Serializable {

    /** SUBMIT event type (see Google cluster trace schema). */
    public static final int EVENT_SUBMIT = 0;

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    /**
     * CSV format (v2.1 task_events):
     * time, missing_info, job_id, task_index, machine_id, event_type, ...
     */
    public static TaskEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestamp = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        long taskIndex = parts[3].isEmpty() ? -1L : Long.parseLong(parts[3]);
        int eventType = parts[5].isEmpty() ? -1 : Integer.parseInt(parts[5]);
        return new TaskEvent(timestamp, jobId, taskIndex, eventType);
    }
}
