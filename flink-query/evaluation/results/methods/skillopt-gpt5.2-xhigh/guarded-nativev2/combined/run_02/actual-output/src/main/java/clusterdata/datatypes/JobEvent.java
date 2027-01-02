package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;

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

    public long getTimestamp() {
        return timestamp;
    }

    public long getTimestampMs() {
        return timestamp / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FAIL || eventType == EVENT_FINISH || eventType == EVENT_KILL;
    }

    public static JobEvent fromCsvLine(String line) {
        long timestamp = 0L;
        long jobId = 0L;
        int eventType = 0;

        int start = 0;
        int field = 0;
        int len = line.length();
        for (int i = 0; i <= len; i++) {
            boolean end = (i == len) || line.charAt(i) == ',';
            if (!end) {
                continue;
            }
            String token = line.substring(start, i);
            switch (field) {
                case 0:
                    if (!token.isEmpty()) {
                        timestamp = Long.parseLong(token);
                    }
                    break;
                case 2:
                    if (!token.isEmpty()) {
                        jobId = Long.parseLong(token);
                    }
                    break;
                case 3:
                    if (!token.isEmpty()) {
                        eventType = Integer.parseInt(token);
                    }
                    return new JobEvent(timestamp, jobId, eventType);
                default:
                    break;
            }

            field++;
            start = i + 1;
        }

        return new JobEvent(timestamp, jobId, eventType);
    }

    @Override
    public String toString() {
        return "JobEvent{timestamp=" + timestamp + ", jobId=" + jobId + ", eventType=" + eventType + '}';
    }
}
