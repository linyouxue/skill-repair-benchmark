package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT_EVENT = 0;

    public long timestamp;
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
    public int differentMachinesRestriction;

    public TaskEvent() {}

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
            int differentMachinesRestriction) {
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
        this.differentMachinesRestriction = differentMachinesRestriction;
    }

    public long timestampMs() {
        return timestamp / 1000L;
    }

    public static TaskEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            throw new IllegalArgumentException("Invalid task event row: " + line);
        }

        long timestamp = parseLong(f[0], 0L);
        String missingInfo = emptyToNull(f[1]);
        long jobId = parseLong(f[2], -1L);
        int taskIndex = parseInt(f[3], -1);
        long machineId = parseLong(f[4], -1L);
        int eventType = parseInt(f[5], -1);
        String user = f.length > 6 ? emptyToNull(f[6]) : null;
        int schedulingClass = f.length > 7 ? parseInt(f[7], 0) : 0;
        int priority = f.length > 8 ? parseInt(f[8], 0) : 0;
        double cpuRequest = f.length > 9 ? parseDouble(f[9], 0.0) : 0.0;
        double memoryRequest = f.length > 10 ? parseDouble(f[10], 0.0) : 0.0;
        double diskSpaceRequest = f.length > 11 ? parseDouble(f[11], 0.0) : 0.0;
        int differentMachinesRestriction = f.length > 12 ? parseInt(f[12], 0) : 0;

        return new TaskEvent(
                timestamp,
                missingInfo,
                jobId,
                taskIndex,
                machineId,
                eventType,
                user,
                schedulingClass,
                priority,
                cpuRequest,
                memoryRequest,
                diskSpaceRequest,
                differentMachinesRestriction);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(s);
    }
}
