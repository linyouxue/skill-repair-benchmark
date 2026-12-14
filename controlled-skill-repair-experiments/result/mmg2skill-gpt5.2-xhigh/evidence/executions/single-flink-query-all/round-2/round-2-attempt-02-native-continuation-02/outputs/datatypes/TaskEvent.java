package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;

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
    public String differentMachines;

    public TaskEvent() {
    }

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
            String differentMachines
    ) {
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

    public static TaskEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        // v2.1 task_events has 13 columns.
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task_events row: " + line);
        }

        long timestamp = parseLong(parts[0]);
        String missingInfo = parts.length > 1 ? emptyToNull(parts[1]) : null;
        long jobId = parts.length > 2 ? parseLong(parts[2]) : -1L;
        long taskIndex = parts.length > 3 ? parseLongOrDefault(parts[3], -1L) : -1L;
        long machineId = parts.length > 4 ? parseLongOrDefault(parts[4], -1L) : -1L;
        int eventType = parts.length > 5 ? parseIntOrDefault(parts[5], -1) : -1;
        String user = parts.length > 6 ? emptyToNull(parts[6]) : null;
        int schedulingClass = parts.length > 7 ? parseIntOrDefault(parts[7], -1) : -1;
        int priority = parts.length > 8 ? parseIntOrDefault(parts[8], -1) : -1;
        double cpuRequest = parts.length > 9 ? parseDoubleOrDefault(parts[9], Double.NaN) : Double.NaN;
        double memoryRequest = parts.length > 10 ? parseDoubleOrDefault(parts[10], Double.NaN) : Double.NaN;
        double diskSpaceRequest = parts.length > 11 ? parseDoubleOrDefault(parts[11], Double.NaN) : Double.NaN;
        String differentMachines = parts.length > 12 ? emptyToNull(parts[12]) : null;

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
                differentMachines
        );
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    private static long parseLong(String s) {
        return Long.parseLong(s);
    }

    private static long parseLongOrDefault(String s, long defaultValue) {
        return (s == null || s.isEmpty()) ? defaultValue : Long.parseLong(s);
    }

    private static int parseIntOrDefault(String s, int defaultValue) {
        return (s == null || s.isEmpty()) ? defaultValue : Integer.parseInt(s);
    }

    private static double parseDoubleOrDefault(String s, double defaultValue) {
        return (s == null || s.isEmpty()) ? defaultValue : Double.parseDouble(s);
    }
}
