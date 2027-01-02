package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Google ClusterData 2011 trace job_events record.
 *
 * CSV columns (v2.1):
 * 0 timestamp (microseconds), 1 missing info, 2 job id, 3 event type,
 * 4 user, 5 scheduling class, 6 job name, 7 logical job name.
 */
public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    // Required for Flink POJO.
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

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    /** Timestamp in event-time milliseconds (Flink uses ms). */
    public long getTimestampMs() {
        return timestamp / 1000L;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL;
    }

    public static JobEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job_events line: " + line);
        }

        long timestamp = parseLong(f, 0, 0L);
        String missing = f.length > 1 ? emptyToNull(f[1]) : null;
        long jobId = parseLong(f, 2, -1L);
        int eventType = parseInt(f, 3, -1);
        String user = f.length > 4 ? emptyToNull(f[4]) : null;
        int schedClass = parseInt(f, 5, -1);
        String jobName = f.length > 6 ? emptyToNull(f[6]) : null;
        String logicalJobName = f.length > 7 ? emptyToNull(f[7]) : null;

        return new JobEvent(timestamp, missing, jobId, eventType, user, schedClass, jobName, logicalJobName);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    private static long parseLong(String[] f, int idx, long defaultVal) {
        if (idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] f, int idx, int defaultVal) {
        if (idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Integer.parseInt(s);
    }
}
