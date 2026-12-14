package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timestamp; // microseconds
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {
    }

    public JobEvent(
            long timestamp,
            String missingInfo,
            long jobId,
            int eventType,
            String user,
            int schedulingClass,
            String jobName,
            String logicalJobName) {
        this.timestamp = timestamp;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.jobName = jobName;
        this.logicalJobName = logicalJobName;
    }

    public long getTimestampMillis() {
        return timestamp / 1_000L;
    }

    public boolean isTerminalEvent() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] p = line.split(",", -1);
        if (p.length < 8) {
            return null;
        }

        JobEvent e = new JobEvent();
        e.timestamp = parseLong(p[0], -1L);
        e.missingInfo = emptyToNull(p[1]);
        e.jobId = parseLong(p[2], -1L);
        e.eventType = parseInt(p[3], -1);
        e.user = emptyToNull(p[4]);
        e.schedulingClass = parseInt(p[5], -1);
        e.jobName = emptyToNull(p[6]);
        e.logicalJobName = emptyToNull(p[7]);
        return e;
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
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException ignored) {
            return defaultValue;
        }
    }

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException ignored) {
            return defaultValue;
        }
    }
}
