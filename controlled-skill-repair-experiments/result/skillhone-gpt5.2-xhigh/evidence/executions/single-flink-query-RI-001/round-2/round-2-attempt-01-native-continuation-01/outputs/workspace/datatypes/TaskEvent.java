package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    // Timestamps are in microseconds in the trace.
    public long timestampMicros;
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

    public TaskEvent() {
    }

    public TaskEvent(
            long timestampMicros,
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
        this.differentMachineConstraint = differentMachineConstraint;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        // Expected schema (v2.1):
        // time, missing_info, job_id, task_index, machine_id, event_type, user, scheduling_class,
        // priority, cpu_request, memory_request, disk_space_request, different_machine_constraint
        String[] p = line.split(",", -1);
        if (p.length < 6) {
            return null;
        }

        long ts = parseLong(p[0], 0L);
        String missing = emptyToNull(p[1]);
        long jobId = parseLong(p[2], -1L);
        long taskIndex = parseLong(p[3], -1L);
        long machineId = parseLong(p[4], -1L);
        int eventType = (int) parseLong(p[5], -1L);

        String user = p.length > 6 ? emptyToNull(p[6]) : null;
        int schedulingClass = p.length > 7 ? (int) parseLong(p[7], 0L) : 0;
        int priority = p.length > 8 ? (int) parseLong(p[8], 0L) : 0;
        double cpuRequest = p.length > 9 ? parseDouble(p[9], 0.0d) : 0.0d;
        double memoryRequest = p.length > 10 ? parseDouble(p[10], 0.0d) : 0.0d;
        double diskSpaceRequest = p.length > 11 ? parseDouble(p[11], 0.0d) : 0.0d;
        int differentMachineConstraint = p.length > 12 ? (int) parseLong(p[12], 0L) : 0;

        return new TaskEvent(
                ts,
                missing,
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
        if (s == null || s.isEmpty()) {
            return null;
        }
        return s;
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(s);
    }
}
