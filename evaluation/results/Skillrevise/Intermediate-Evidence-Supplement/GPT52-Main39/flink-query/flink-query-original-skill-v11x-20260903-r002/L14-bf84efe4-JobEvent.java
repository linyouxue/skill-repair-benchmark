package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_FINISH = 4;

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
        // job_events schema (v2.1):
        // 0 timestamp, 1 missing_info, 2 job_id, 3 event_type, ...
        String[] f = line.split(",", -1);
        if (f.length < 4 || f[0].isEmpty() || f[2].isEmpty() || f[3].isEmpty()) {
            return null;
        }
        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
