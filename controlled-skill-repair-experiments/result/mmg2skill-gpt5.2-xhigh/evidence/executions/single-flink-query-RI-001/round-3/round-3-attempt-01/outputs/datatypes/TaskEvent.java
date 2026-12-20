package clusterdata.datatypes;

import java.io.Serializable;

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

    // Timestamp in microseconds (as in the trace files).
    public long timestamp;

    public String missingInfo;
    public long jobId;
    public long taskIndex;
    public long machineId;
    public int eventType;

    public String user;
    public int schedulingClass;
    public int priority;

    public double cpuRequest;
    public double memoryRequest;
    public double diskSpaceRequest;

    public int differentMachineConstraint;

    public TaskEvent() {}

    public long timestampMillis() {
        return timestamp / 1000L;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        // Keep empty strings (some fields are empty in the trace).
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: " + line);
        }

        TaskEvent e = new TaskEvent();
        e.timestamp = parseLong(parts, 0, 0L);
        e.missingInfo = emptyToNull(parts, 1);
        e.jobId = parseLong(parts, 2, -1L);
        e.taskIndex = parseLong(parts, 3, -1L);
        e.machineId = parseLong(parts, 4, -1L);
        e.eventType = parseInt(parts, 5, -1);

        e.user = parts.length > 6 ? emptyToNull(parts, 6) : null;
        e.schedulingClass = parts.length > 7 ? parseInt(parts, 7, 0) : 0;
        e.priority = parts.length > 8 ? parseInt(parts, 8, 0) : 0;

        e.cpuRequest = parts.length > 9 ? parseDouble(parts, 9, 0.0) : 0.0;
        e.memoryRequest = parts.length > 10 ? parseDouble(parts, 10, 0.0) : 0.0;
        e.diskSpaceRequest = parts.length > 11 ? parseDouble(parts, 11, 0.0) : 0.0;
        e.differentMachineConstraint = parts.length > 12 ? parseInt(parts, 12, 0) : 0;

        return e;
    }

    private static long parseLong(String[] parts, int idx, long defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] parts, int idx, int defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String[] parts, int idx, double defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(s);
    }

    private static String emptyToNull(String[] parts, int idx) {
        if (idx >= parts.length) {
            return null;
        }
        String s = parts[idx];
        return (s == null || s.isEmpty()) ? null : s;
    }
}
