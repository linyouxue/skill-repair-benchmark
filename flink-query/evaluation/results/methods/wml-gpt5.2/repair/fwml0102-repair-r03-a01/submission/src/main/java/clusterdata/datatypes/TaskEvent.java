package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Task scheduling event from Google cluster-usage traces.
 *
 * <p>Schema (v2.1):
 * <pre>
 * timestamp, missing_info, job_id, task_index, machine_id, event_type,
 * user, scheduling_class, priority, cpu_request, memory_request,
 * disk_space_request, different_machine_constraint
 * </pre>
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int taskIndex;
    public Long machineId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public int priority;
    public double cpuRequest;
    public double memoryRequest;
    public double diskSpaceRequest;
    public int differentMachineConstraint;

    // Flink POJO requirements
    public TaskEvent() {}

    public static TaskEvent fromCsvLine(String line) {
        // Keep empty strings for missing fields.
        String[] f = line.split(",", -1);
        if (f.length < 13) {
            throw new IllegalArgumentException(
                    "Invalid task event line, expected 13 fields but got " + f.length);
        }

        TaskEvent e = new TaskEvent();
        e.timestamp = parseLong(f[0]);
        e.missingInfo = emptyToNull(f[1]);
        e.jobId = parseLong(f[2]);
        e.taskIndex = parseIntOrDefault(f[3], 0);
        e.machineId = parseNullableLong(f[4]);
        e.eventType = parseIntOrDefault(f[5], 0);
        e.user = emptyToNull(f[6]);
        e.schedulingClass = parseIntOrDefault(f[7], 0);
        e.priority = parseIntOrDefault(f[8], 0);
        e.cpuRequest = parseDoubleOrDefault(f[9], 0.0d);
        e.memoryRequest = parseDoubleOrDefault(f[10], 0.0d);
        e.diskSpaceRequest = parseDoubleOrDefault(f[11], 0.0d);
        e.differentMachineConstraint = parseIntOrDefault(f[12], 0);
        return e;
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

    private static int parseIntOrDefault(String s, int def) {
        if (s == null || s.isEmpty()) {
            return def;
        }
        return Integer.parseInt(s);
    }

    private static double parseDoubleOrDefault(String s, double def) {
        if (s == null || s.isEmpty()) {
            return def;
        }
        return Double.parseDouble(s);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }
}
