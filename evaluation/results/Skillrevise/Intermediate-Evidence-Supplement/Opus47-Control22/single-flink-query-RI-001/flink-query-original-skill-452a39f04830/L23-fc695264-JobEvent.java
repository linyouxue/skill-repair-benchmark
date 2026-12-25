package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {
    private static final long serialVersionUID = 1L;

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
        if (line == null || line.isEmpty()) return null;
        String[] p = line.split(",", -1);
        if (p.length < 4) return null;
        try {
            long ts = Long.parseLong(p[0]);
            long jid = Long.parseLong(p[2]);
            int et = Integer.parseInt(p[3]);
            return new JobEvent(ts, jid, et);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    public long getTimestamp() { return timestamp; }
    public long getJobId() { return jobId; }
    public int getEventType() { return eventType; }

    @Override
    public String toString() {
        return "JobEvent(ts=" + timestamp + ",jobId=" + jobId + ",eventType=" + eventType + ")";
    }
}
