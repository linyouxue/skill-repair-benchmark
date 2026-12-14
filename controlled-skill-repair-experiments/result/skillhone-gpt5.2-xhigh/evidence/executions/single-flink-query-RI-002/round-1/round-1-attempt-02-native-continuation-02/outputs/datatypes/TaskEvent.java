package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public enum EventType {
        SUBMIT(0),
        SCHEDULE(1),
        EVICT(2),
        FAIL(3),
        FINISH(4),
        KILL(5);

        public final int code;

        EventType(int code) {
            this.code = code;
        }
    }

    public long timestampMicros;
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
            long timestampMicros,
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
            int differentMachinesConstraint
    ) {
        this.timestampMicros = timestampMicros;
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

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);

        long timestampMicros = parseLong(parts, 0, 0L);
        String missingInfo = getString(parts, 1);
        long jobId = parseLong(parts, 2, 0L);
        int taskIndex = parseInt(parts, 3, 0);
        long machineId = parseLong(parts, 4, -1L);
        int eventType = parseInt(parts, 5, -1);
        String user = getString(parts, 6);
        int schedulingClass = parseInt(parts, 7, 0);
        int priority = parseInt(parts, 8, 0);
        double cpuRequest = parseDouble(parts, 9, 0.0);
        double memoryRequest = parseDouble(parts, 10, 0.0);
        double diskSpaceRequest = parseDouble(parts, 11, 0.0);
        int differentMachinesConstraint = parseInt(parts, 12, 0);

        return new TaskEvent(
                timestampMicros,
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
                differentMachinesConstraint
        );
    }

    private static String getString(String[] parts, int idx) {
        if (idx >= parts.length) {
            return "";
        }
        return parts[idx];
    }

    private static long parseLong(String[] parts, int idx, long defaultVal) {
        if (idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] parts, int idx, int defaultVal) {
        if (idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String[] parts, int idx, double defaultVal) {
        if (idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Double.parseDouble(s);
    }
}
