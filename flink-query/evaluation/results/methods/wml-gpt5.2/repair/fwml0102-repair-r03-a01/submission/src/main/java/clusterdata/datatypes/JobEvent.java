package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Job scheduling event from Google cluster-usage traces.
 *
 * <p>Schema (v2.1):
 * <pre>
 * timestamp, missing_info, job_id, event_type, user,
 * scheduling_class, job_name, logical_job_name
 * </pre>
 */
public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    // Flink POJO requirements
    public JobEvent() {}

    public static JobEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 8) {
            throw new IllegalArgumentException(
                    "Invalid job event line, expected 8 fields but got " + f.length);
        }

        JobEvent e = new JobEvent();
        e.timestamp = parseLong(f[0]);
        e.missingInfo = emptyToNull(f[1]);
        e.jobId = parseLong(f[2]);
        e.eventType = parseIntOrDefault(f[3], 0);
        e.user = emptyToNull(f[4]);
        e.schedulingClass = parseIntOrDefault(f[5], 0);
        e.jobName = emptyToNull(f[6]);
        e.logicalJobName = emptyToNull(f[7]);
        return e;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL
                || eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_LOST;
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) {
            return 0L;
        }
        return Long.parseLong(s);
    }

    private static int parseIntOrDefault(String s, int def) {
        if (s == null || s.isEmpty()) {
            return def;
        }
        return Integer.parseInt(s);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }
}
