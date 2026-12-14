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

    public long timestamp;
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
            long jobId,
            int eventType,
            String user,
            int schedulingClass,
            String jobName,
            String logicalJobName) {
        this.timestamp = timestamp;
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

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isTerminalEvent() {
        return eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_FAIL
                || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        // job_events format (v2.1):
        // time, missing info, job ID, event type, user, scheduling class, job name, logical job name
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }

        long timestamp = parseLong(parts[0], 0L);
        long jobId = parseLong(parts[2], 0L);
        int eventType = parseInt(parts[3], -1);
        String user = parts.length > 4 ? parts[4] : "";
        int schedulingClass = parts.length > 5 ? parseInt(parts[5], -1) : -1;
        String jobName = parts.length > 6 ? parts[6] : "";
        String logicalJobName = parts.length > 7 ? parts[7] : "";

        return new JobEvent(timestamp, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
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
