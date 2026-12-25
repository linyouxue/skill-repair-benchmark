package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {
    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;

    public final long timestampMicros;
    public final long jobId;
    public final int eventType;

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL;
    }

    public static JobEvent fromCsvLine(String line) {
        // job_events schema (v2.1):
        // time, missing info, job ID, event type, ...
        String[] f = line.split(",", -1);
        long ts = parseLong(f, 0, 0L);
        long jobId = parseLong(f, 2, -1L);
        int eventType = (int) parseLong(f, 3, -1L);
        return new JobEvent(ts, jobId, eventType);
    }

    private static long parseLong(String[] f, int idx, long defaultVal) {
        if (idx < 0 || idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }
}
