package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {
    public static final int EVENT_TYPE_FAIL = 3;
    public static final int EVENT_TYPE_FINISH = 4;
    public static final int EVENT_TYPE_KILL = 5;

    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        return eventType == EVENT_TYPE_FAIL || eventType == EVENT_TYPE_FINISH || eventType == EVENT_TYPE_KILL;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestampMicros = Long.parseLong(parts[0]);
        long timestampMs = timestampMicros / 1000L;
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[3]);
        return new JobEvent(timestampMs, jobId, eventType);
    }
}
