package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Represents a single row from the Google ClusterData 2011 trace
 * {@code job_events} table. All timestamps are in microseconds.
 *
 * <p>Column layout (CSV):
 * <pre>
 *  0: time (microseconds)
 *  1: missing info
 *  2: job ID
 *  3: event type (0=SUBMIT, 1=SCHEDULE, 2=EVICT, 3=FAIL,
 *                 4=FINISH, 5=KILL, 6=LOST,
 *                 7=UPDATE_PENDING, 8=UPDATE_RUNNING)
 *  4: user name
 *  5: scheduling class
 *  6: job name
 *  7: logical job name
 * </pre>
 */
public class JobEvent implements Serializable {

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
    public int eventType;
    public String userName;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {}

    public static JobEvent fromCsv(String line) {
        String[] p = line.split(",", -1);
        JobEvent j = new JobEvent();
        j.time = parseLong(p[0], 0L);
        j.missingInfo = p[1];
        j.jobId = parseLong(p[2], 0L);
        j.eventType = parseInt(p[3], -1);
        j.userName = p[4];
        j.schedulingClass = parseInt(p[5], -1);
        j.jobName = p[6];
        j.logicalJobName = p.length > 7 ? p[7] : "";
        return j;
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
        return "JobEvent{time=" + time + ", jobId=" + jobId + ", eventType=" + eventType + "}";
    }
}
