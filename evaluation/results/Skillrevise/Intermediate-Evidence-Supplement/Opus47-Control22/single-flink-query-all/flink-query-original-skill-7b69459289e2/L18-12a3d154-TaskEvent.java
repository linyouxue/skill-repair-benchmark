package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Represents a single task event from the Google cluster-usage trace.
 * Fields follow the task_events schema (13 columns).
 */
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
    public String user;
    public int schedulingClass;
    public int priority;
    public String cpuRequest;
    public String ramRequest;
    public String diskRequest;
    public String differentMachineConstraint;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        if (line == null || line.isEmpty()) return null;
        String[] f = line.split(",", -1);
        if (f.length < 6) return null;
        try {
            TaskEvent t = new TaskEvent();
            t.timestamp = Long.parseLong(f[0].trim());
            t.missingInfo = f[1];
            t.jobId = Long.parseLong(f[2].trim());
            t.taskIndex = f[3].isEmpty() ? -1L : Long.parseLong(f[3].trim());
            t.machineId = f[4];
            t.eventType = Integer.parseInt(f[5].trim());
            if (f.length > 6) t.user = f[6];
            if (f.length > 7 && !f[7].isEmpty()) t.schedulingClass = Integer.parseInt(f[7].trim());
            if (f.length > 8 && !f[8].isEmpty()) t.priority = Integer.parseInt(f[8].trim());
            if (f.length > 9) t.cpuRequest = f[9];
            if (f.length > 10) t.ramRequest = f[10];
            if (f.length > 11) t.diskRequest = f[11];
            if (f.length > 12) t.differentMachineConstraint = f[12];
            return t;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    @Override
    public String toString() {
        return "TaskEvent{ts=" + timestamp + ", jobId=" + jobId
                + ", taskIndex=" + taskIndex + ", eventType=" + eventType + "}";
    }
}
