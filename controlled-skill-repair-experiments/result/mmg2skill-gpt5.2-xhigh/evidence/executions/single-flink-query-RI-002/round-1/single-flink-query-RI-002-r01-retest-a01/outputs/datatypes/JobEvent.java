package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Google cluster trace job event record.
 *
 * <p>Schema (v2.1): (time, missing_info, job_id, event_type, user, scheduling_class,
 * job_name, logical_job_name)
 */
public class JobEvent implements Serializable {

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    // Required by Flink POJO type extraction.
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

    /** Timestamp in milliseconds (Flink event-time is in milliseconds by convention). */
    public long getTimestampMillis() {
        return timestamp / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static JobEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 8) {
            throw new IllegalArgumentException(
                    "Invalid job event row (expected 8 columns, got " + parts.length + "): " + line);
        }

        long timestamp = Long.parseLong(parts[0].trim());
        String missingInfo = emptyToNull(parts[1]);
        long jobId = Long.parseLong(parts[2].trim());
        int eventType = Integer.parseInt(parts[3].trim());
        String user = emptyToNull(parts[4]);
        int schedulingClass = parseIntOrDefault(parts[5], 0);
        String jobName = emptyToNull(parts[6]);
        String logicalJobName = emptyToNull(parts[7]);

        return new JobEvent(
                timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static String emptyToNull(String s) {
        if (s == null) {
            return null;
        }
        String trimmed = s.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }

    private static int parseIntOrDefault(String s, int defaultVal) {
        if (s == null) {
            return defaultVal;
        }
        String trimmed = s.trim();
        return trimmed.isEmpty() ? defaultVal : Integer.parseInt(trimmed);
    }
}
