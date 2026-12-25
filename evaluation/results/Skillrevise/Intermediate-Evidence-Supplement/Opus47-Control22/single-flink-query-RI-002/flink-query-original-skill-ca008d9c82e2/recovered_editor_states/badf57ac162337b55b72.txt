package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Represents a single row from the Google ClusterData 2011 trace
 * {@code task_events} table. All timestamps are in microseconds.
 *
 * <p>Column layout (CSV):
 * <pre>
 *  0: time (microseconds)
 *  1: missing info
 *  2: job ID
 *  3: task index
 *  4: machine ID
 *  5: event type (0=SUBMIT, 1=SCHEDULE, 2=EVICT, 3=FAIL,
 *                 4=FINISH, 5=KILL, 6=LOST,
 *                 7=UPDATE_PENDING, 8=UPDATE_RUNNING)
 *  6: user name
 *  7: scheduling class
 *  8: priority
 *  9: CPU request
 * 10: memory request
 * 11: disk space request
 * 12: different machines restriction
 * </pre>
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

    public long time;
    public String missingInfo;
    public long jobId;
    public long taskIndex;
    public String machineId;
    public int eventType;
    public String userName;
    public int schedulingClass;
    public int priority;
    public String cpuRequest;
    public String memoryRequest;
    public String diskSpaceRequest;
    public String differentMachinesRestriction;

    public TaskEvent() {}

    public static TaskEvent fromCsv(String line) {
        String[] p = line.split(",", -1);
        TaskEvent t = new TaskEvent();
        t.time = parseLong(p[0], 0L);
        t.missingInfo = p[1];
        t.jobId = parseLong(p[2], 0L);
        t.taskIndex = parseLong(p[3], -1L);
        t.machineId = p[4];
        t.eventType = parseInt(p[5], -1);
        t.userName = p[6];
        t.schedulingClass = parseInt(p[7], -1);
        t.priority = parseInt(p[8], -1);
        t.cpuRequest = p[9];
        t.memoryRequest = p[10];
        t.diskSpaceRequest = p[11];
        t.differentMachinesRestriction = p[12];
        return t;
    }

    private static long parseLong(String s, long def) {
        if (s == null || s.isEmpty()) return def;
        return Long.parseLong(s);
    }

    private static int parseInt(String s, int def) {
        if (s == null || s.isEmpty()) return def;
        return Integer.parseInt(s);
    }

    @Override
    public String toString() {
        return "TaskEvent{time=" + time + ", jobId=" + jobId
                + ", taskIndex=" + taskIndex + ", eventType=" + eventType + "}";
    }
}
