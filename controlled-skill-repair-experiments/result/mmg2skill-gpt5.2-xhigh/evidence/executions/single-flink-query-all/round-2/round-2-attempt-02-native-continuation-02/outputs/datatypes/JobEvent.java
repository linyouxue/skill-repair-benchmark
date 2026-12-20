package clusterdata.datatypes;

import java.io.Serializable;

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
            String logicalJobName
    ) {
        this.timestamp = timestamp;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.jobName = jobName;
        this.logicalJobName = logicalJobName;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        // v2.1 job_events has 8 columns.
        if (parts.length < 4) {
            throw new IllegalArgumentException("Invalid job_events row: " + line);
        }

        long timestamp = parseLong(parts[0]);
        String missingInfo = parts.length > 1 ? emptyToNull(parts[1]) : null;
        long jobId = parts.length > 2 ? parseLong(parts[2]) : -1L;
        int eventType = parts.length > 3 ? parseIntOrDefault(parts[3], -1) : -1;
        String user = parts.length > 4 ? emptyToNull(parts[4]) : null;
        int schedulingClass = parts.length > 5 ? parseIntOrDefault(parts[5], -1) : -1;
        String jobName = parts.length > 6 ? emptyToNull(parts[6]) : null;
        String logicalJobName = parts.length > 7 ? emptyToNull(parts[7]) : null;

        return new JobEvent(timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    private static long parseLong(String s) {
        return Long.parseLong(s);
    }

    private static int parseIntOrDefault(String s, int defaultValue) {
        return (s == null || s.isEmpty()) ? defaultValue : Integer.parseInt(s);
    }
}
