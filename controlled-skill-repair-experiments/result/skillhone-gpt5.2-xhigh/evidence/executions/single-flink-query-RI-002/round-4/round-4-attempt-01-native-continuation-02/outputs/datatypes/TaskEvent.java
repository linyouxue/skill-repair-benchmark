package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int taskIndex;
    public Long machineId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public int priority;
    public Double cpuRequest;
    public Double memoryRequest;
    public Double diskSpaceRequest;
    public Integer differentMachineConstraint;

    public TaskEvent() {
    }

    public TaskEvent(long timestamp,
                     String missingInfo,
                     long jobId,
                     int taskIndex,
                     Long machineId,
                     int eventType,
                     String user,
                     int schedulingClass,
                     int priority,
                     Double cpuRequest,
                     Double memoryRequest,
                     Double diskSpaceRequest,
                     Integer differentMachineConstraint) {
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

        long timestamp = Long.parseLong(f[0]);
        String missingInfo = emptyToNull(f[1]);
        long jobId = Long.parseLong(f[2]);
        int taskIndex = parseIntOrDefault(f, 3, 0);
        Long machineId = parseLongOrNull(f, 4);
        int eventType = parseIntOrDefault(f, 5, 0);
        String user = f.length > 6 ? emptyToNull(f[6]) : null;
        int schedulingClass = parseIntOrDefault(f, 7, 0);
        int priority = parseIntOrDefault(f, 8, 0);
        Double cpuRequest = parseDoubleOrNull(f, 9);
        Double memoryRequest = parseDoubleOrNull(f, 10);
        Double diskRequest = parseDoubleOrNull(f, 11);
        Integer differentMachineConstraint = parseIntOrNull(f, 12);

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
                diskRequest,
                differentMachineConstraint
        );
    }

    private static String emptyToNull(String s) {
        return s == null || s.isEmpty() ? null : s;
    }

    private static int parseIntOrDefault(String[] f, int idx, int defaultValue) {
        if (idx >= f.length || f[idx] == null || f[idx].isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(f[idx]);
    }

    private static Integer parseIntOrNull(String[] f, int idx) {
        if (idx >= f.length || f[idx] == null || f[idx].isEmpty()) {
            return null;
        }
        return Integer.parseInt(f[idx]);
    }

    private static Long parseLongOrNull(String[] f, int idx) {
        if (idx >= f.length || f[idx] == null || f[idx].isEmpty()) {
            return null;
        }
        return Long.parseLong(f[idx]);
    }

    private static Double parseDoubleOrNull(String[] f, int idx) {
        if (idx >= f.length || f[idx] == null || f[idx].isEmpty()) {
            return null;
        }
        return Double.parseDouble(f[idx]);
    }
}
