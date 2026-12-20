package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Job events schema (CSV, gzipped) from the Google cluster trace.
 *
 * Columns:
 * 0 timestamp (microseconds)
 * 1 missing info
 * 2 job id
 * 3 event type
 * 4 user
 * 5 scheduling class
 * 6 job name
 * 7 logical job name
 */
public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;
    public static final int EVENT_UPDATE = 7;

    public long timestamp;
    public String missingInfo;

    public long jobId;
    public int eventType;

    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    // Required by Flink POJO serializer.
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
        return timestamp / 1_000L;
    }

    public static JobEvent fromCsv(String line) {
        String[] c = line.split(",", -1);
        if (c.length < 8) {
            throw new IllegalArgumentException(
                    "Invalid job event record, expected 8 columns but got " + c.length);
        }

        return new JobEvent(
                parseLong(c[0], 0L),
                c[1],
                parseLong(c[2], -1L),
                parseInt(c[3], -1),
                c[4],
                parseInt(c[5], -1),
                c[6],
                c[7]);
    }

    private static long parseLong(String s, long defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String s, int defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Integer.parseInt(s);
    }
}
