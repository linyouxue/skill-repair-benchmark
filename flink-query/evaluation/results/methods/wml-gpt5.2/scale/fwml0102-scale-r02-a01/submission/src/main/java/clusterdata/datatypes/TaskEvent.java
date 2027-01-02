package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a record from the Google cluster {@code task_events} table.
 */
public class TaskEvent implements Serializable {

    public long timestampMicros;
    public long jobId;
    public int taskIndex;
    public int eventType;

    // Flink POJO requirement.
    public TaskEvent() {}

    public TaskEvent(long timestampMicros, long jobId, int taskIndex, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getTaskIndex() {
        return taskIndex;
    }

    public int getEventType() {
        return eventType;
    }

    /**
     * Parses a single CSV line from {@code task_events}.
     *
     * <p>Expected columns (v2.1):
     * timestamp, missing_info, job_id, task_index, machine_id, event_type, user,
     * scheduling_class, priority, cpu_request, memory_request, disk_space_request,
     * different_machines_restriction
     */
    public static TaskEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        long ts = parseLong(parts[0], -1L);
        long jobId = parseLong(parts[2], -1L);
        int taskIndex = (int) parseLong(parts[3], -1L);
        int eventType = (int) parseLong(parts[5], -1L);

        if (ts < 0 || jobId < 0 || taskIndex < 0 || eventType < 0) {
            return null;
        }
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }
}
