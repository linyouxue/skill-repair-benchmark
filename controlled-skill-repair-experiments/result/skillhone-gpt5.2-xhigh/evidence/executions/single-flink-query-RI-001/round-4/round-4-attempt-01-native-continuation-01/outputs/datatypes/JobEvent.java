package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int SUBMIT = 0;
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

    public long getTimestampMillis() {
        return timestamp / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isTerminal() {
        return eventType == FAIL || eventType == FINISH || eventType == KILL || eventType == LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        if (line == null) {
            return null;
        }
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            return null;
        }
        if (f[0].isEmpty() || f[2].isEmpty() || f[3].isEmpty()) {
            return null;
        }

        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
