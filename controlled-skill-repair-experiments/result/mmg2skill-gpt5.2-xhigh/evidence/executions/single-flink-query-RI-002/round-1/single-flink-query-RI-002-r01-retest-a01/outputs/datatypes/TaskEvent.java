package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Google cluster trace task event record.
 *
 * <p>Schema (v2.1):
 * (time, missing_info, job_id, task_index, machine_id, event_type, user,
 * scheduling_class, priority, cpu_request, memory_request, disk_space_request,
 * different_machine_constraint)
 */
public class TaskEvent implements Serializable {

    public long timestamp;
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
    public int differentMachineConstraint;

    // Required by Flink POJO type extraction.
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
            int differentMachineConstraint) {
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
        this.differentMachineConstraint = differentMachineConstraint;
    }

    public long getTimestamp() {
        return timestamp;
    }

    /** Timestamp in milliseconds (Flink event-time is in milliseconds by convention). */
    public long getTimestampMillis() {
        return timestamp / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsv(String line) {
        // Keep empty fields.
        String[] parts = line.split(",", -1);
        if (parts.length < 13) {
            throw new IllegalArgumentException(
                    "Invalid task event row (expected 13 columns, got " + parts.length + "): " + line);
        }

        long timestamp = Long.parseLong(parts[0].trim());
        String missingInfo = emptyToNull(parts[1]);
        long jobId = Long.parseLong(parts[2].trim());
        long taskIndex = Long.parseLong(parts[3].trim());
        Long machineId = parts[4].isEmpty() ? null : Long.parseLong(parts[4].trim());
        int eventType = Integer.parseInt(parts[5].trim());
        String user = emptyToNull(parts[6]);
        int schedulingClass = parseIntOrDefault(parts[7], 0);
        int priority = parseIntOrDefault(parts[8], 0);
        double cpuRequest = parseDoubleOrDefault(parts[9], 0.0d);
        double memoryRequest = parseDoubleOrDefault(parts[10], 0.0d);
        double diskSpaceRequest = parseDoubleOrDefault(parts[11], 0.0d);
        int differentMachineConstraint = parseIntOrDefault(parts[12], 0);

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
                differentMachineConstraint);
    }

    private static String emptyToNull(String s) {
        if (s == null) {
            return null;
        }
        String trimmed = s.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }

    private static int parseIntOrDefault(String s, int defaultVal) {
        if (s == null) {
            return defaultVal;
        }
        String trimmed = s.trim();
        return trimmed.isEmpty() ? defaultVal : Integer.parseInt(trimmed);
    }

    private static double parseDoubleOrDefault(String s, double defaultVal) {
        if (s == null) {
            return defaultVal;
        }
        String trimmed = s.trim();
        return trimmed.isEmpty() ? defaultVal : Double.parseDouble(trimmed);
    }
}
