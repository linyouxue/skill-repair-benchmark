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

    public long timestampMicros;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsvLine(String line) {
        // job_events schema (v2.1):
        // time, missing_info, job_id, event_type, user, scheduling_class, job_name, logical_job_name
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: expected >= 4 fields");
        }

        long ts = parseLong(f[0], 0L);
        long jobId = parseLong(f[2], -1L);
        int eventType = (int) parseLong(f[3], -1L);
        return new JobEvent(ts, jobId, eventType);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }
}
