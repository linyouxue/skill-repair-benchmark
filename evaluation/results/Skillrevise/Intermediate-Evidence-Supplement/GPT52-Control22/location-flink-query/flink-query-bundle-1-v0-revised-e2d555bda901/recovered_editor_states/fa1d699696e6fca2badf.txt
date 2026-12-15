package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {
    // job_events schema (v2.1):
    // 0: time (microseconds)
    // 1: missing info
    // 2: job ID
    // 3: event type
    // 4: user
    // 5: scheduling class
    // 6: job name
    // 7: logical job name

    // Based on observed sample data and the published v2.1 schema:
    // 4 = FINISH
    public static final int EVENT_FINISH = 4;

    public long timestampUs;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {
    }

    public long getTimestampMillis() {
        return timestampUs / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isFinish() {
        return eventType == EVENT_FINISH;
    }

    public static JobEvent fromCsvLine(String line) {
        if (line == null) {
            return null;
        }
        String trimmed = line.trim();
        if (trimmed.isEmpty()) {
            return null;
        }

        String[] f = trimmed.split(",", -1);
        if (f.length < 8) {
            throw new IllegalArgumentException("Invalid job event line, expected 8 columns but got " + f.length);
        }

        JobEvent e = new JobEvent();
        e.timestampUs = parseLong(f[0], 0L);
        e.missingInfo = f[1];
        e.jobId = parseLong(f[2], -1L);
        e.eventType = (int) parseLong(f[3], -1L);
        e.user = f[4];
        e.schedulingClass = (int) parseLong(f[5], -1L);
        e.jobName = f[6];
        e.logicalJobName = f[7];
        return e;
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }
}
