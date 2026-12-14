package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Job events from the Google cluster-usage traces.
 *
 * CSV columns (v2.1):
 * 0: time (microseconds)
 * 1: missing info
 * 2: job ID
 * 3: event type
 * 4: user
 * 5: scheduling class
 * 6: job name
 * 7: logical job name
 */
public class JobEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;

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

    public long getTimestamp() {
        return timestamp;
    }

    public long getTimestampMillis() {
        return timestamp / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isTerminal() {
        return eventType == FAIL || eventType == FINISH || eventType == KILL;
    }

    public static JobEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job event row: " + line);
        }

        long timestamp = parseLongOrNeg1(f[0]);
        String missingInfo = emptyToNull(f[1]);
        long jobId = parseLongOrNeg1(f[2]);
        int eventType = f.length > 3 && !f[3].isEmpty() ? Integer.parseInt(f[3]) : -1;
        String user = f.length > 4 ? emptyToNull(f[4]) : null;
        int schedulingClass = f.length > 5 && !f[5].isEmpty() ? Integer.parseInt(f[5]) : -1;
        String jobName = f.length > 6 ? emptyToNull(f[6]) : null;
        String logicalJobName = f.length > 7 ? emptyToNull(f[7]) : null;

        return new JobEvent(timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static long parseLongOrNeg1(String s) {
        if (s == null || s.isEmpty()) {
            return -1L;
        }
        return Long.parseLong(s);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }
}
