package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_FINISH = 4;

    public long timestamp; // milliseconds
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

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static JobEvent fromCsv(String line) {
        // job_events schema (v2.1):
        // time, missing_info, job_id, event_type, user, scheduling_class, job_name, logical_job_name
        String[] f = line.split(",", -1);
        if (f.length < 8) {
            throw new IllegalArgumentException("Invalid job event line with " + f.length + " fields");
        }

        long timeMicros = parseLong(f[0], 0L);
        long tsMillis = timeMicros / 1000L;

        return new JobEvent(
                tsMillis,
                emptyToNull(f[1]),
                parseLong(f[2], -1L),
                (int) parseLong(f[3], -1L),
                emptyToNull(f[4]),
                (int) parseLong(f[5], -1L),
                emptyToNull(f[6]),
                emptyToNull(f[7]));
    }

    private static long parseLong(String s, long defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static String emptyToNull(String s) {
        if (s == null || s.isEmpty()) {
            return null;
        }
        return s;
    }
}
