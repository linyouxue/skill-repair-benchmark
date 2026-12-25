package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {
    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        JobEvent e = new JobEvent();
        e.timestamp = Long.parseLong(parts[0]);
        e.jobId = Long.parseLong(parts[2]);
        e.eventType = Integer.parseInt(parts[3]);
        return e;
    }

    @Override
    public String toString() {
        return "JobEvent{ts=" + timestamp + ",jobId=" + jobId + ",type=" + eventType + "}";
    }
}
