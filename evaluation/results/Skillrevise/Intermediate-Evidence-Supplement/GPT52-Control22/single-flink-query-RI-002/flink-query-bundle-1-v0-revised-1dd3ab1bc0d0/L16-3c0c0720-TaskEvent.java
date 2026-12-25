package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp; // milliseconds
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

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsv(String line) {
        // task_events schema (v2.1):
        // time, missing_info, job_id, task_index, machine_id, event_type, user,
        // scheduling_class, priority, cpu_request, memory_request, disk_space_request,
        // different_machine_constraint
        String[] f = line.split(",", -1);
        if (f.length < 13) {
            throw new IllegalArgumentException("Invalid task event line with " + f.length + " fields");
        }

        long timeMicros = parseLong(f[0], 0L);
        long tsMillis = timeMicros / 1000L;

        return new TaskEvent(
                tsMillis,
                emptyToNull(f[1]),
                parseLong(f[2], -1L),
                parseLong(f[3], -1L),
                parseLong(f[4], -1L),
                (int) parseLong(f[5], -1L),
                emptyToNull(f[6]),
                (int) parseLong(f[7], -1L),
                (int) parseLong(f[8], -1L),
                parseDouble(f[9], 0.0),
                parseDouble(f[10], 0.0),
                parseDouble(f[11], 0.0),
                (int) parseLong(f[12], 0L));
    }

    private static long parseLong(String s, long defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static double parseDouble(String s, double defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Double.parseDouble(s);
    }

    private static String emptyToNull(String s) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        return s;
    }
}
