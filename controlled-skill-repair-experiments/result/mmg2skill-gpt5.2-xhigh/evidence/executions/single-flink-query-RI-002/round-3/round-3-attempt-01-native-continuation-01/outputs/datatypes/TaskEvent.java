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

    public long timestamp; // microseconds
    public String missingInfo;
    public long jobId;
    public int taskIndex;
    public long machineId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public int priority;
    public double cpuRequest;
    public double memoryRequest;
    public double diskSpaceRequest;
    public int differentMachinesConstraint;

    public TaskEvent() {
    }

    public TaskEvent(
            long timestamp,
            String missingInfo,
            long jobId,
            int taskIndex,
            long machineId,
            int eventType,
            String user,
            int schedulingClass,
            int priority,
            double cpuRequest,
            double memoryRequest,
            double diskSpaceRequest,
            int differentMachinesConstraint) {
        this.timestamp = timestamp;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.priority = priority;
        this.cpuRequest = cpuRequest;
        this.memoryRequest = memoryRequest;
        this.diskSpaceRequest = diskSpaceRequest;
        this.differentMachinesConstraint = differentMachinesConstraint;
    }

    public long getTimestampMillis() {
        return timestamp / 1_000L;
    }

    public static TaskEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] p = line.split(",", -1);
        if (p.length < 13) {
            return null;
        }

        TaskEvent e = new TaskEvent();
        e.timestamp = parseLong(p[0], -1L);
        e.missingInfo = emptyToNull(p[1]);
        e.jobId = parseLong(p[2], -1L);
        e.taskIndex = parseInt(p[3], -1);
        e.machineId = parseLong(p[4], -1L);
        e.eventType = parseInt(p[5], -1);
        e.user = emptyToNull(p[6]);
        e.schedulingClass = parseInt(p[7], -1);
        e.priority = parseInt(p[8], -1);
        e.cpuRequest = parseDouble(p[9], Double.NaN);
        e.memoryRequest = parseDouble(p[10], Double.NaN);
        e.diskSpaceRequest = parseDouble(p[11], Double.NaN);
        e.differentMachinesConstraint = parseInt(p[12], -1);
        return e;
    }

    private static String emptyToNull(String s) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        return s;
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException ignored) {
            return defaultValue;
        }
    }

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException ignored) {
            return defaultValue;
        }
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Double.parseDouble(s);
        } catch (NumberFormatException ignored) {
            return defaultValue;
        }
    }
}
