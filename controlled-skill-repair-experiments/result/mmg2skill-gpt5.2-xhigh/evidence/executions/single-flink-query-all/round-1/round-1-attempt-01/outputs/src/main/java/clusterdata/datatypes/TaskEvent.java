package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public long machineId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public int priority;
    public double cpuRequest;
    public double memoryRequest;
    public double diskRequest;
    public int differentMachineConstraint;

    public TaskEvent() {
    }

    public TaskEvent(
            long timestamp,
            long jobId,
            long taskIndex,
            long machineId,
            int eventType,
            String user,
            int schedulingClass,
            int priority,
            double cpuRequest,
            double memoryRequest,
            double diskRequest,
            int differentMachineConstraint) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.priority = priority;
        this.cpuRequest = cpuRequest;
        this.memoryRequest = memoryRequest;
        this.diskRequest = diskRequest;
        this.differentMachineConstraint = differentMachineConstraint;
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
        // task_events format (v2.1):
        // time, missing info, job ID, task index, machine ID, event type, user, scheduling class, priority,
        // CPU request, memory request, disk space request, different-machines constraint
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: " + line);
        }

        long timestamp = parseLong(parts[0], 0L);
        long jobId = parseLong(parts[2], 0L);
        long taskIndex = parseLong(parts[3], -1L);
        long machineId = parseLong(parts[4], -1L);
        int eventType = parseInt(parts[5], -1);
        String user = parts.length > 6 ? parts[6] : "";
        int schedulingClass = parts.length > 7 ? parseInt(parts[7], -1) : -1;
        int priority = parts.length > 8 ? parseInt(parts[8], -1) : -1;
        double cpuRequest = parts.length > 9 ? parseDouble(parts[9], 0.0d) : 0.0d;
        double memoryRequest = parts.length > 10 ? parseDouble(parts[10], 0.0d) : 0.0d;
        double diskRequest = parts.length > 11 ? parseDouble(parts[11], 0.0d) : 0.0d;
        int differentMachineConstraint = parts.length > 12 ? parseInt(parts[12], 0) : 0;

        return new TaskEvent(
                timestamp,
                jobId,
                taskIndex,
                machineId,
                eventType,
                user,
                schedulingClass,
                priority,
                cpuRequest,
                memoryRequest,
                diskRequest,
                differentMachineConstraint);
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
