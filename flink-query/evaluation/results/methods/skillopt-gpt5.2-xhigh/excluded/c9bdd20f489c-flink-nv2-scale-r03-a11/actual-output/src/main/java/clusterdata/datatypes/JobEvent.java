package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestamp() {
        return timestamp;
    }

    public long getTimestampMillis() {
        return timestamp / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isTerminalEvent() {
        return eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_FAIL
                || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] fields = line.split(",", -1);
        long timestamp = Long.parseLong(fields[0]);
        long jobId = Long.parseLong(fields[2]);
        int eventType = Integer.parseInt(fields[3]);
        return new JobEvent(timestamp, jobId, eventType);
    }
}
