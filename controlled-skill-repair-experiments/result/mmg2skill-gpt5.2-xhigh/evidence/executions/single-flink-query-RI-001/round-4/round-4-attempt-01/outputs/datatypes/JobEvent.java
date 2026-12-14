package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;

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

    public long timestampMillis() {
        return timestampMicros / 1000L;
    }

    public boolean isTerminal() {
        return eventType == FINISH || eventType == KILL || eventType == FAIL || eventType == LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long tsMicros = parseLong(parts, 0, 0L);
        long jobId = parseLong(parts, 2, 0L);
        int eventType = parseInt(parts, 3, -1);
        return new JobEvent(tsMicros, jobId, eventType);
    }

    private static long parseLong(String[] parts, int idx, long defaultVal) {
        if (idx < 0 || idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultVal;
        }
    }

    private static int parseInt(String[] parts, int idx, int defaultVal) {
        if (idx < 0 || idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            return defaultVal;
        }
    }
}
