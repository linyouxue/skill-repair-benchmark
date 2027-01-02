package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timeMicros;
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

    @SuppressWarnings("unused")
    public TaskEvent() {}

    public TaskEvent(
            long timeMicros,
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
            int differentMachinesConstraint) {
        this.timeMicros = timeMicros;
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

    public long eventTime() {
        return timeMicros;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] f = split(line, 13);
        return new TaskEvent(
                parseLong(f[0], 0L),
                emptyToNull(f[1]),
                parseLong(f[2], 0L),
                parseInt(f[3], 0),
                parseLong(f[4], -1L),
                parseInt(f[5], -1),
                emptyToNull(f[6]),
                parseInt(f[7], 0),
                parseInt(f[8], 0),
                parseDouble(f[9], 0.0),
                parseDouble(f[10], 0.0),
                parseDouble(f[11], 0.0),
                parseInt(f[12], 0));
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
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

    private static String[] split(String line, int expected) {
        String[] out = new String[expected];
        int field = 0;
        int start = 0;
        int len = line.length();
        for (int i = 0; i <= len && field < expected; i++) {
            if (i == len || line.charAt(i) == ',') {
                out[field++] = line.substring(start, i);
                start = i + 1;
            }
        }
        while (field < expected) {
            out[field++] = "";
        }
        return out;
    }
}
