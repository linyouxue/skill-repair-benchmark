package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    // task_events schema (v2.1):
    // 0: time (microseconds)
    // 1: missing info
    // 2: job ID
    // 3: task index
    // 4: machine ID
    // 5: event type
    // 6: user
    // 7: scheduling class
    // 8: priority
    // 9: CPU request
    // 10: memory request
    // 11: disk space request
    // 12: different machines constraint

    public static final int EVENT_SUBMIT = 0;

    public long timestampUs;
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
    public int differentMachineConstraint;

    public TaskEvent() {
    }

    public long getTimestampMillis() {
        return timestampUs / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        if (line == null) {
            return null;
        }
        String trimmed = line.trim();
        if (trimmed.isEmpty()) {
            return null;
        }

        String[] f = trimmed.split(",", -1);
        if (f.length < 13) {
            throw new IllegalArgumentException("Invalid task event line, expected 13 columns but got " + f.length);
        }

        TaskEvent e = new TaskEvent();
        e.timestampUs = parseLong(f[0], 0L);
        e.missingInfo = f[1];
        e.jobId = parseLong(f[2], -1L);
        e.taskIndex = (int) parseLong(f[3], -1L);
        e.machineId = parseLong(f[4], -1L);
        e.eventType = (int) parseLong(f[5], -1L);
        e.user = f[6];
        e.schedulingClass = (int) parseLong(f[7], -1L);
        e.priority = (int) parseLong(f[8], -1L);
        e.cpuRequest = parseDouble(f[9], Double.NaN);
        e.memoryRequest = parseDouble(f[10], Double.NaN);
        e.diskSpaceRequest = parseDouble(f[11], Double.NaN);
        e.differentMachineConstraint = (int) parseLong(f[12], -1L);
        return e;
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
