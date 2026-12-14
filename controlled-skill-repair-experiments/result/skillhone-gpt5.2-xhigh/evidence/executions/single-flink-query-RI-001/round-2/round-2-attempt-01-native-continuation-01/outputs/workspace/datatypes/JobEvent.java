package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_FINISH = 4;

    // Timestamps are in microseconds in the trace.
    public long timestampMicros;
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
            long timestampMicros,
            String missingInfo,
            long jobId,
            int eventType,
            String user,
            int schedulingClass,
            String jobName,
            String logicalJobName) {
        this.timestampMicros = timestampMicros;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.jobName = jobName;
        this.logicalJobName = logicalJobName;
    }

    public boolean isFinish() {
        return eventType == EVENT_FINISH;
    }

    public static JobEvent fromCsvLine(String line) {
        // Expected schema (v2.1):
        // time, missing_info, job_id, event_type, user, scheduling_class, job_name, logical_job_name
        String[] p = line.split(",", -1);
        if (p.length < 4) {
            return null;
        }

        long ts = parseLong(p[0], 0L);
        String missing = emptyToNull(p[1]);
        long jobId = parseLong(p[2], -1L);
        int eventType = (int) parseLong(p[3], -1L);

        String user = p.length > 4 ? emptyToNull(p[4]) : null;
        int schedulingClass = p.length > 5 ? (int) parseLong(p[5], 0L) : 0;
        String jobName = p.length > 6 ? emptyToNull(p[6]) : null;
        String logicalJobName = p.length > 7 ? emptyToNull(p[7]) : null;

        return new JobEvent(ts, missing, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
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
