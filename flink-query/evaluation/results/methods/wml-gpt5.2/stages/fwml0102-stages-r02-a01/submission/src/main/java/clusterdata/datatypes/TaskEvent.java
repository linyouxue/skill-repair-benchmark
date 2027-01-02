package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp; // microseconds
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

    public static TaskEvent fromCsvLine(String line) {
        // task_events format (v2.1):
        // time, missing info, job ID, task index, machine ID, event type, user,
        // scheduling class, priority, cpu request, ram request, disk request, different-machines constraint
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: " + line);
        }

        long timestampMicros = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        long taskIndex = Long.parseLong(parts[3]);
        int eventType = Integer.parseInt(parts[5]);

        return new TaskEvent(timestampMicros, jobId, taskIndex, eventType);
    }
}
