package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Task events from the Google cluster-usage traces.
 *
 * CSV columns (v2.1):
 * 0: time (microseconds)
 * 1: missing info
 * 2: job ID
 * 3: task index
 * 4: machine ID
 * 5: event type
 * 6: user
 * 7: scheduling class
 * 8: priority
 * 9: CPU request
 * 10: memory request
 * 11: disk space request
 * 12: different-machine constraint
 */
public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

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

    // Required for Flink POJO.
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
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            throw new IllegalArgumentException("Invalid task event row: " + line);
        }

        long timestamp = parseLongOrNeg1(f[0]);
        String missingInfo = emptyToNull(f[1]);
        long jobId = parseLongOrNeg1(f[2]);
        long taskIndex = f.length > 3 && !f[3].isEmpty() ? Long.parseLong(f[3]) : -1L;
        Long machineId = f.length > 4 && !f[4].isEmpty() ? Long.valueOf(f[4]) : null;
        int eventType = f.length > 5 && !f[5].isEmpty() ? Integer.parseInt(f[5]) : -1;
        String user = f.length > 6 ? emptyToNull(f[6]) : null;
        int schedulingClass = f.length > 7 && !f[7].isEmpty() ? Integer.parseInt(f[7]) : -1;
        int priority = f.length > 8 && !f[8].isEmpty() ? Integer.parseInt(f[8]) : -1;
        double cpuRequest = f.length > 9 && !f[9].isEmpty() ? Double.parseDouble(f[9]) : 0.0;
        double memoryRequest = f.length > 10 && !f[10].isEmpty() ? Double.parseDouble(f[10]) : 0.0;
        double diskSpaceRequest = f.length > 11 && !f[11].isEmpty() ? Double.parseDouble(f[11]) : 0.0;
        int differentMachineConstraint =
                f.length > 12 && !f[12].isEmpty() ? Integer.parseInt(f[12]) : 0;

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

    private static long parseLongOrNeg1(String s) {
        if (s == null || s.isEmpty()) {
            return -1L;
        }
        return Long.parseLong(s);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }
}
