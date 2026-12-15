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

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int taskIndex;
    public String machineId;
    public int eventType;
    public String userName;
    public int schedulingClass;
    public int priority;
    public double cpuRequest;
    public double ramRequest;
    public double diskRequest;
    public int differentMachineConstraint;

    public TaskEvent() {}

    public static TaskEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        TaskEvent e = new TaskEvent();
        e.timestamp = parseLong(f[0], 0L);
        e.missingInfo = f[1];
        e.jobId = parseLong(f[2], 0L);
        e.taskIndex = parseInt(f[3], 0);
        e.machineId = f[4];
        e.eventType = parseInt(f[5], -1);
        e.userName = f[6];
        e.schedulingClass = parseInt(f[7], 0);
        e.priority = parseInt(f[8], 0);
        e.cpuRequest = parseDouble(f[9], 0.0);
        e.ramRequest = parseDouble(f[10], 0.0);
        e.diskRequest = parseDouble(f[11], 0.0);
        e.differentMachineConstraint = f.length > 12 ? parseInt(f[12], 0) : 0;
        return e;
    }

    private static long parseLong(String s, long def) {
        if (s == null || s.isEmpty()) return def;
        try { return Long.parseLong(s); } catch (NumberFormatException ex) { return def; }
    }

    private static int parseInt(String s, int def) {
        if (s == null || s.isEmpty()) return def;
        try { return Integer.parseInt(s); } catch (NumberFormatException ex) { return def; }
    }

    private static double parseDouble(String s, double def) {
        if (s == null || s.isEmpty()) return def;
        try { return Double.parseDouble(s); } catch (NumberFormatException ex) { return def; }
    }

    @Override
    public String toString() {
        return "TaskEvent{jobId=" + jobId + ", taskIndex=" + taskIndex
                + ", timestamp=" + timestamp + ", eventType=" + eventType + "}";
    }
}
