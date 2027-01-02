package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public long timestampUs;
    public long jobId;
    public long taskIndex;
    public long machineId;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampUs, long jobId, long taskIndex, long machineId, int eventType) {
        this.timestampUs = timestampUs;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public long getTimestampUs() {
        return timestampUs;
    }

    public long getTimestampMs() {
        return timestampUs / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    /**
     * Parse a single Google cluster trace task_event CSV line.
     * Expected columns (v2.x):
     * 0 time, 1 missing, 2 job_id, 3 task_index, 4 machine_id, 5 event_type, ...
     */
    public static TaskEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task event line (expected >= 6 columns): " + line);
        }

        long tsUs = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        long taskIndex = parts[3].isEmpty() ? -1L : Long.parseLong(parts[3]);
        long machineId = parts[4].isEmpty() ? -1L : Long.parseLong(parts[4]);
        int eventType = Integer.parseInt(parts[5]);

        return new TaskEvent(tsUs, jobId, taskIndex, machineId, eventType);
    }
}
