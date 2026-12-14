package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;

    public long timestampMicros;
    public long jobId;
    public int taskIndex;
    public long machineId;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestampMicros, long jobId, int taskIndex, long machineId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsv(String line) {
        if (line == null) {
            return null;
        }
        String trimmed = line.trim();
        if (trimmed.isEmpty()) {
            return null;
        }

        String[] parts = trimmed.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        long timestampMicros = parseLong(parts[0], -1L);
        long jobId = parseLong(parts[2], -1L);
        int taskIndex = (int) parseLong(parts[3], -1L);
        long machineId = parseLong(parts[4], -1L);
        int eventType = (int) parseLong(parts[5], -1L);

        if (timestampMicros < 0 || jobId < 0 || eventType < 0) {
            return null;
        }
        return new TaskEvent(timestampMicros, jobId, taskIndex, machineId, eventType);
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
