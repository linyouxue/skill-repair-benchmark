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
    public long timestampMicros;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.timestampMs = timestampMicros / 1000L;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsv(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        long tsMicros = parseLong(parts[0], -1L);
        long jobId = parseLong(parts[2], -1L);
        int eventType = (int) parseLong(parts[3], -1L);

        if (tsMicros < 0 || jobId < 0 || eventType < 0) {
            return null;
        }

        return new JobEvent(tsMicros, jobId, eventType);
    }

    public boolean isTerminal() {
        return eventType == FINISH || eventType == FAIL || eventType == KILL || eventType == LOST;
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }
}
