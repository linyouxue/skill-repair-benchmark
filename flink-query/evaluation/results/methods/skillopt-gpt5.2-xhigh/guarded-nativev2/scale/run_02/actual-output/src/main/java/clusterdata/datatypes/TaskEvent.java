package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Task event record from the Google ClusterData traces (task_events table).
 *
 * <p>CSV schema (v2.1):
 * <pre>
 * time,missing info,job ID,task index,machine ID,event type,user,scheduling class,
 * priority,CPU request,RAM request,disk space request,different machine constraint
 * </pre>
 *
 * <p>This is a Flink POJO.
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestamp;      // microseconds
    public long timestampMs;    // milliseconds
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

    // Required for Flink POJO.
    public TaskEvent() {
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 13) {
            throw new IllegalArgumentException(
                    "Invalid task event CSV line, expected 13 fields but got " + f.length);
        }

        TaskEvent e = new TaskEvent();
        e.timestamp = parseLong(f[0], 0L);
        e.timestampMs = e.timestamp / 1000L;
        e.missingInfo = emptyToNull(f[1]);
        e.jobId = parseLong(f[2], -1L);
        e.taskIndex = parseLong(f[3], -1L);
        e.machineId = parseLong(f[4], -1L);
        e.eventType = parseInt(f[5], -1);
        e.user = emptyToNull(f[6]);
        e.schedulingClass = parseInt(f[7], -1);
        e.priority = parseInt(f[8], -1);
        e.cpuRequest = parseDouble(f[9], 0.0);
        e.memoryRequest = parseDouble(f[10], 0.0);
        e.diskSpaceRequest = parseDouble(f[11], 0.0);
        e.differentMachineConstraint = parseInt(f[12], 0);
        return e;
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

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(s);
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(s);
    }
}
