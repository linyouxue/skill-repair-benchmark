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
    public long taskIndex;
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
        e.timestamp = parseLong(f[0]);
        e.missingInfo = f[1];
        e.jobId = parseLong(f[2]);
        e.taskIndex = parseLong(f[3]);
        e.machineId = f.length > 4 ? f[4] : "";
        e.eventType = (int) parseLong(f[5]);
        e.userName = f.length > 6 ? f[6] : "";
        e.schedulingClass = (int) parseLong(f.length > 7 ? f[7] : "");
        e.priority = (int) parseLong(f.length > 8 ? f[8] : "");
        e.cpuRequest = parseDouble(f.length > 9 ? f[9] : "");
        e.ramRequest = parseDouble(f.length > 10 ? f[10] : "");
        e.diskRequest = parseDouble(f.length > 11 ? f[11] : "");
        e.differentMachineConstraint = (int) parseLong(f.length > 12 ? f[12] : "");
        return e;
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) return 0L;
        return Long.parseLong(s);
    }

    private static double parseDouble(String s) {
        if (s == null || s.isEmpty()) return 0.0;
        return Double.parseDouble(s);
    }

    @Override
    public String toString() {
        return "TaskEvent(ts=" + timestamp + ", jobId=" + jobId + ", taskIndex=" + taskIndex
                + ", eventType=" + eventType + ")";
    }
}
