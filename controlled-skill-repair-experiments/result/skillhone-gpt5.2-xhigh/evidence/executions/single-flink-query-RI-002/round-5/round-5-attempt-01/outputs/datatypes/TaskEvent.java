package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Task events schema (CSV, gzipped) from the Google cluster trace.
 *
 * Columns:
 * 0 timestamp (microseconds)
 * 1 missing info
 * 2 job id
 * 3 task index
 * 4 machine id
 * 5 event type
 * 6 user
 * 7 scheduling class
 * 8 priority
 * 9 CPU request
 * 10 memory request
 * 11 disk space request
 * 12 different machine constraint
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;
    public static final int EVENT_UPDATE = 7;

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
    public int differentMachineConstraint;

    // Required by Flink POJO serializer.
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

    public long timestampMillis() {
        return timestamp / 1_000L;
    }

    public static TaskEvent fromCsv(String line) {
        String[] c = line.split(",", -1);
        if (c.length < 13) {
            throw new IllegalArgumentException(
                    "Invalid task event record, expected 13 columns but got " + c.length);
        }

        return new TaskEvent(
                parseLong(c[0], 0L),
                c[1],
                parseLong(c[2], -1L),
                parseLong(c[3], -1L),
                parseLong(c[4], -1L),
                parseInt(c[5], -1),
                c[6],
                parseInt(c[7], -1),
                parseInt(c[8], -1),
                parseDouble(c[9], Double.NaN),
                parseDouble(c[10], Double.NaN),
                parseDouble(c[11], Double.NaN),
                parseInt(c[12], -1));
    }

    private static long parseLong(String s, long defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String s, int defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String s, double defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Double.parseDouble(s);
    }
}
