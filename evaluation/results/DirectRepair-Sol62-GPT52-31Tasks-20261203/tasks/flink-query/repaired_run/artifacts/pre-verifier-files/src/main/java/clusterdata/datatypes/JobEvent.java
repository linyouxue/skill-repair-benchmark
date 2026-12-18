package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int FINISH = 4;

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

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public static JobEvent fromCsv(String line) {
        String[] fields = line.split(",", -1);
        long timestamp = Long.parseLong(fields[0]);
        long jobId = Long.parseLong(fields[2]);
        int eventType = Integer.parseInt(fields[3]);
        return new JobEvent(timestamp, jobId, eventType);
    }
}
