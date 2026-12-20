package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;

    public long timestamp; // microseconds
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {}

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

    public long timestampMillis() {
        return timestamp / 1000L;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] p = line.split(",", -1);
        if (p.length < 8) {
            throw new IllegalArgumentException("Invalid job event line, expected 8 columns but got " + p.length);
        }

        long timestamp = parseLong(p[0], 0L);
        String missing = emptyToNull(p[1]);
        long jobId = parseLong(p[2], 0L);
        int eventType = (int) parseLong(p[3], -1L);
        String user = emptyToNull(p[4]);
        int schedulingClass = (int) parseLong(p[5], 0L);
        String jobName = emptyToNull(p[6]);
        String logicalJobName = emptyToNull(p[7]);

        return new JobEvent(timestamp, missing, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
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
}
