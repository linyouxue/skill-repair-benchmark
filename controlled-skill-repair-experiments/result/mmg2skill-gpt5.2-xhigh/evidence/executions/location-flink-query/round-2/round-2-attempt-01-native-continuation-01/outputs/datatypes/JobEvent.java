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

    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        return eventType == FAIL || eventType == FINISH || eventType == KILL || eventType == LOST;
    }

    public static JobEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }
        long timestampMicros = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(timestampMicros / 1000L, jobId, eventType);
    }
}
