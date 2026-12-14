package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;

    /** Timestamp in microseconds. */
    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    // Required for Flink POJO serialization.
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

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isTerminal() {
        return eventType == FAIL || eventType == FINISH || eventType == KILL || eventType == LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 8) {
            throw new IllegalArgumentException(
                    "Invalid job event line, expected >= 8 columns but got " + parts.length);
        }

        long timestamp = parseLong(parts[0]);
        String missingInfo = emptyToNull(parts[1]);
        long jobId = parseLong(parts[2]);
        int eventType = parseInt(parts[3]);
        String user = emptyToNull(parts[4]);
        int schedulingClass = parseInt(parts[5]);
        String jobName = emptyToNull(parts[6]);
        String logicalJobName = emptyToNull(parts[7]);

        return new JobEvent(
                timestamp,
                missingInfo,
                jobId,
                eventType,
                user,
                schedulingClass,
                jobName,
                logicalJobName);
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) {
            return 0L;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String s) {
        if (s == null || s.isEmpty()) {
            return 0;
        }
        return Integer.parseInt(s);
    }
}
