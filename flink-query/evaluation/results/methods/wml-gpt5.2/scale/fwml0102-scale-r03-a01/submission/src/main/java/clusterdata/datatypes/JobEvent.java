package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int SUBMIT_EVENT = 0;
    public static final int SCHEDULE_EVENT = 1;
    public static final int FAIL_EVENT = 3;
    public static final int FINISH_EVENT = 4;
    public static final int KILL_EVENT = 5;
    public static final int LOST_EVENT = 6;

    public long timestamp;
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

    public long timestampMs() {
        return timestamp / 1000L;
    }

    public boolean isTerminal() {
        return eventType == FAIL_EVENT
                || eventType == FINISH_EVENT
                || eventType == KILL_EVENT
                || eventType == LOST_EVENT;
    }

    public static JobEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job event row: " + line);
        }

        long timestamp = parseLong(f[0], 0L);
        String missingInfo = emptyToNull(f[1]);
        long jobId = parseLong(f[2], -1L);
        int eventType = parseInt(f[3], -1);
        String user = f.length > 4 ? emptyToNull(f[4]) : null;
        int schedulingClass = f.length > 5 ? parseInt(f[5], 0) : 0;
        String jobName = f.length > 6 ? emptyToNull(f[6]) : null;
        String logicalJobName = f.length > 7 ? emptyToNull(f[7]) : null;

        return new JobEvent(
                timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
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
