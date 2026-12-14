package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    // Timestamp in microseconds (as in the trace files).
    public long timestamp;

    public String missingInfo;
    public long jobId;
    public int eventType;

    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {}

    public long timestampMillis() {
        return timestamp / 1000L;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }

        JobEvent e = new JobEvent();
        e.timestamp = parseLong(parts, 0, 0L);
        e.missingInfo = emptyToNull(parts, 1);
        e.jobId = parseLong(parts, 2, -1L);
        e.eventType = parseInt(parts, 3, -1);

        e.user = parts.length > 4 ? emptyToNull(parts, 4) : null;
        e.schedulingClass = parts.length > 5 ? parseInt(parts, 5, 0) : 0;
        e.jobName = parts.length > 6 ? emptyToNull(parts, 6) : null;
        e.logicalJobName = parts.length > 7 ? emptyToNull(parts, 7) : null;

        return e;
    }

    private static long parseLong(String[] parts, int idx, long defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] parts, int idx, int defaultValue) {
        if (idx >= parts.length) {
            return defaultValue;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(s);
    }

    private static String emptyToNull(String[] parts, int idx) {
        if (idx >= parts.length) {
            return null;
        }
        String s = parts[idx];
        return (s == null || s.isEmpty()) ? null : s;
    }
}
