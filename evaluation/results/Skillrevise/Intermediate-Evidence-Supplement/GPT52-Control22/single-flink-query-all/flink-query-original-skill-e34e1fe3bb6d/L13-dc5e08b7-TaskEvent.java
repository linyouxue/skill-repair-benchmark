package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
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
    public int differentMachinesConstraint;

    public TaskEvent() {}

    public TaskEvent(
            long timestamp,
            String missingInfo,
            long jobId,
            long taskIndex,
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

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: " + line);
        }

        long timestamp = parseLong(f[0], 0L);
        String missingInfo = emptyToNull(f[1]);
        long jobId = parseLong(f[2], -1L);
        long taskIndex = f.length > 3 ? parseLong(f[3], -1L) : -1L;
        long machineId = f.length > 4 ? parseLong(f[4], -1L) : -1L;
        int eventType = f.length > 5 ? (int) parseLong(f[5], -1L) : -1;
        String user = f.length > 6 ? emptyToNull(f[6]) : null;
        int schedulingClass = f.length > 7 ? (int) parseLong(f[7], -1L) : -1;
        int priority = f.length > 8 ? (int) parseLong(f[8], -1L) : -1;
        double cpuRequest = f.length > 9 ? parseDouble(f[9], Double.NaN) : Double.NaN;
        double memoryRequest = f.length > 10 ? parseDouble(f[10], Double.NaN) : Double.NaN;
        double diskSpaceRequest = f.length > 11 ? parseDouble(f[11], Double.NaN) : Double.NaN;
        int differentMachinesConstraint = f.length > 12 ? (int) parseLong(f[12], -1L) : -1;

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
                differentMachinesConstraint);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(s);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }
}
