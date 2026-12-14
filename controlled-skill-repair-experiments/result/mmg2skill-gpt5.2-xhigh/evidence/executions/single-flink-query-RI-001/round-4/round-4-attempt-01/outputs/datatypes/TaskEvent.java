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
    public long taskIndex;
    public long machineId;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, long machineId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public long timestampMillis() {
        return timestampMicros / 1000L;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long tsMicros = parseLong(parts, 0, 0L);
        long jobId = parseLong(parts, 2, 0L);
        long taskIndex = parseLong(parts, 3, -1L);
        long machineId = parseLong(parts, 4, -1L);
        int eventType = parseInt(parts, 5, -1);
        return new TaskEvent(tsMicros, jobId, taskIndex, machineId, eventType);
    }

    private static long parseLong(String[] parts, int idx, long defaultVal) {
        if (idx < 0 || idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultVal;
        }
    }

    private static int parseInt(String[] parts, int idx, int defaultVal) {
        if (idx < 0 || idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            return defaultVal;
        }
    }
}
