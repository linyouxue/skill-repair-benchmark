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

    public long timestampMs;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestampMs, long jobId, int eventType) {
        this.timestampMs = timestampMs;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestampUs = parseLong(parts, 0);
        long jobId = parseLong(parts, 2);
        int eventType = parseInt(parts, 3);
        return new JobEvent(timestampUs / 1000L, jobId, eventType);
    }

    public static boolean isTerminalEventType(int eventType) {
        return eventType == FAIL || eventType == FINISH || eventType == KILL || eventType == LOST;
    }

    private static long parseLong(String[] parts, int idx) {
        if (idx >= parts.length) {
            return -1L;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return -1L;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] parts, int idx) {
        if (idx >= parts.length) {
            return -1;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return -1;
        }
        return Integer.parseInt(s);
    }
}
