package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp; // microseconds
    public String missingInfo;
    public long jobId;
    public long taskIndex;
    public Long machineId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public int priority;
    public double cpuRequest;
    public double memoryRequest;
    public double diskSpaceRequest;
    public int differentMachines;

    public TaskEvent() {}

    public TaskEvent(
            long timestamp,
            String missingInfo,
            long jobId,
            long taskIndex,
            Long machineId,
            int eventType,
            String user,
            int schedulingClass,
            int priority,
            double cpuRequest,
            double memoryRequest,
            double diskSpaceRequest,
            int differentMachines) {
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
        this.differentMachines = differentMachines;
    }

    public long timestampMillis() {
        return timestamp / 1000L;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] p = line.split(",", -1);
        if (p.length < 13) {
            throw new IllegalArgumentException("Invalid task event line, expected 13 columns but got " + p.length);
        }

        long timestamp = parseLong(p[0], 0L);
        String missing = emptyToNull(p[1]);
        long jobId = parseLong(p[2], 0L);
        long taskIndex = parseLong(p[3], 0L);
        Long machineId = parseNullableLong(p[4]);
        int eventType = (int) parseLong(p[5], -1L);
        String user = emptyToNull(p[6]);
        int schedulingClass = (int) parseLong(p[7], 0L);
        int priority = (int) parseLong(p[8], 0L);
        double cpu = parseDouble(p[9], 0.0);
        double mem = parseDouble(p[10], 0.0);
        double disk = parseDouble(p[11], 0.0);
        int diffMachines = (int) parseLong(p[12], 0L);

        return new TaskEvent(
                timestamp,
                missing,
                jobId,
                taskIndex,
                machineId,
                eventType,
                user,
                schedulingClass,
                priority,
                cpu,
                mem,
                disk,
                diffMachines);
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
        return Long.parseLong(s);
    }

    private static Long parseNullableLong(String s) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        return Long.parseLong(s);
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(s);
    }
}
