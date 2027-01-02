package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Job event record from the Google ClusterData traces (job_events table).
 *
 * <p>CSV schema (v2.1):
 * <pre>
 * time,missing info,job ID,event type,user,scheduling class,job name,logical job name
 * </pre>
 *
 * <p>This is a Flink POJO.
 */
public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timestamp;      // microseconds
    public long timestampMs;    // milliseconds
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    // Required for Flink POJO.
    public JobEvent() {
    }

    public static JobEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 8) {
            throw new IllegalArgumentException(
                    "Invalid job event CSV line, expected 8 fields but got " + f.length);
        }

        JobEvent e = new JobEvent();
        e.timestamp = parseLong(f[0], 0L);
        e.timestampMs = e.timestamp / 1000L;
        e.missingInfo = emptyToNull(f[1]);
        e.jobId = parseLong(f[2], -1L);
        e.eventType = parseInt(f[3], -1);
        e.user = emptyToNull(f[4]);
        e.schedulingClass = parseInt(f[5], -1);
        e.jobName = emptyToNull(f[6]);
        e.logicalJobName = emptyToNull(f[7]);
        return e;
    }

    /**
     * Returns true if this event means the job has ended.
     *
     * <p>In the trace, terminal events include FINISH, FAIL, KILL, and LOST.
     */
    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL || eventType == EVENT_LOST;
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
}
