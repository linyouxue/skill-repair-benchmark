package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;
    public static final int UPDATE_PENDING = 7;
    public static final int UPDATE_RUNNING = 8;

    /** Timestamp in microseconds. */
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
    public int differentMachinesRestriction;

    // Required for Flink POJO serialization.
    public TaskEvent() {
    }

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
        String[] parts = line.split(",", -1);
        if (parts.length < 13) {
            throw new IllegalArgumentException(
                    "Invalid task event line, expected >= 13 columns but got " + parts.length);
        }

        long timestamp = parseLong(parts[0]);
        String missingInfo = emptyToNull(parts[1]);
        long jobId = parseLong(parts[2]);
        long taskIndex = parseLong(parts[3]);
        Long machineId = parseNullableLong(parts[4]);
        int eventType = parseInt(parts[5]);
        String user = emptyToNull(parts[6]);
        int schedulingClass = parseInt(parts[7]);
        int priority = parseInt(parts[8]);
        double cpuRequest = parseDouble(parts[9]);
        double memoryRequest = parseDouble(parts[10]);
        double diskSpaceRequest = parseDouble(parts[11]);
        int differentMachinesRestriction = parseInt(parts[12]);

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

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) {
            return 0L;
        }
        return Long.parseLong(s);
    }

    private static Long parseNullableLong(String s) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String s) {
        if (s == null || s.isEmpty()) {
            return 0;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String s) {
        if (s == null || s.isEmpty()) {
            return 0.0d;
        }
        return Double.parseDouble(s);
    }
}
