package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    // Timestamp in milliseconds (source data is microseconds).
    public long timestamp;
    public long jobId;
    public int eventType;

    // Required for Flink POJO.
    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL
                || eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        long tsMicros = parseLong(parts[0], -1);
        if (tsMicros < 0) {
            return null;
        }

        long jobId = parseLong(parts[2], -1);
        if (jobId < 0) {
            return null;
        }

        int eventType = (int) parseLong(parts[3], -1);
        if (eventType < 0) {
            return null;
        }

        long tsMillis = tsMicros / 1000L;
        return new JobEvent(tsMillis, jobId, eventType);
    }

    private static long parseLong(String s, long defaultVal) {
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultVal;
        }
    }
}
