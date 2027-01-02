package clusterdata.datatypes;

import java.io.Serializable;

/**
 * POJO for Google cluster trace job_events records.
 *
 * The raw dataset timestamps are in microseconds.
 */
public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;

    public long timestampMicros;
    public long timestampMillis;

    public String missingInfo;

    public long jobId;
    public int eventType;

    public String user;
    public int schedulingClass;

    public String jobName;
    public String logicalJobName;

    // Flink POJO requirement.
    public JobEvent() {}

    public long getJobId() {
        return jobId;
    }

    public long getEventTimeMillis() {
        if (timestampMillis != 0L || timestampMicros == 0L) {
            return timestampMillis;
        }
        return timestampMicros / 1_000L;
    }

    public boolean isTerminal() {
        // In the trace, terminal job events are EVICT/FAIL/FINISH/KILL.
        return eventType == EVENT_EVICT
                || eventType == EVENT_FAIL
                || eventType == EVENT_FINISH
                || eventType == EVENT_KILL;
    }

    public static JobEvent fromCsvLine(String line) {
        // Columns (v2.1):
        // 0 time, 1 missing info, 2 job ID, 3 event type,
        // 4 user, 5 scheduling class, 6 job name, 7 logical job name
        String[] p = line.split(",", -1);
        if (p.length < 4) {
            return null;
        }

        JobEvent e = new JobEvent();

        e.timestampMicros = parseLong(p, 0, 0L);
        e.timestampMillis = e.timestampMicros / 1_000L;

        e.missingInfo = getString(p, 1);

        e.jobId = parseLong(p, 2, 0L);
        e.eventType = (int) parseLong(p, 3, 0L);

        e.user = getString(p, 4);
        e.schedulingClass = (int) parseLong(p, 5, 0L);

        e.jobName = getString(p, 6);
        e.logicalJobName = getString(p, 7);

        return e;
    }

    private static String getString(String[] p, int idx) {
        if (idx >= p.length) {
            return null;
        }
        if (p[idx] == null || p[idx].isEmpty()) {
            return null;
        }
        return p[idx];
    }

    private static long parseLong(String[] p, int idx, long defaultVal) {
        if (idx >= p.length) {
            return defaultVal;
        }
        String s = p[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }
}
