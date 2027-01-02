package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Google ClusterData 2011 trace task_events record.
 *
 * CSV columns (v2.1):
 * 0 timestamp (microseconds), 1 missing info, 2 job id, 3 task index, 4 machine id,
 * 5 event type, 6 user, 7 scheduling class, 8 priority, 9 cpu request,
 * 10 ram request, 11 disk request, 12 different machine constraint.
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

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
    public double ramRequest;
    public double diskRequest;
    public int differentMachineConstraint;

    // Required for Flink POJO.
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
            double ramRequest,
            double diskRequest,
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
        this.ramRequest = ramRequest;
        this.diskRequest = diskRequest;
        this.differentMachineConstraint = differentMachineConstraint;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    /** Timestamp in event-time milliseconds (Flink uses ms). */
    public long getTimestampMs() {
        return timestamp / 1000L;
    }

    public static TaskEvent fromCsv(String line) {
        // Keep empty fields.
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            throw new IllegalArgumentException("Invalid task_events line: " + line);
        }

        long timestamp = parseLong(f, 0, 0L);
        String missing = f.length > 1 ? emptyToNull(f[1]) : null;
        long jobId = parseLong(f, 2, -1L);
        long taskIndex = parseLong(f, 3, -1L);
        long machineId = parseLong(f, 4, -1L);
        int eventType = parseInt(f, 5, -1);
        String user = f.length > 6 ? emptyToNull(f[6]) : null;
        int schedClass = parseInt(f, 7, -1);
        int priority = parseInt(f, 8, -1);
        double cpu = parseDouble(f, 9, 0.0);
        double ram = parseDouble(f, 10, 0.0);
        double disk = parseDouble(f, 11, 0.0);
        int diffMachine = parseInt(f, 12, 0);

        return new TaskEvent(
                timestamp,
                missing,
                jobId,
                taskIndex,
                machineId,
                eventType,
                user,
                schedClass,
                priority,
                cpu,
                ram,
                disk,
                diffMachine);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    private static long parseLong(String[] f, int idx, long defaultVal) {
        if (idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] f, int idx, int defaultVal) {
        if (idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String[] f, int idx, double defaultVal) {
        if (idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Double.parseDouble(s);
    }
}
