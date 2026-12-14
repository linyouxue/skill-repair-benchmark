package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    // Google cluster traces: timestamp is in microseconds.
    public long timestamp;
    public long jobId;
    public int eventType;

    // Job event types (v2.1)
    public static final int FINISH = 4;

    public JobEvent() {}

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

    public static JobEvent fromCsvLine(String line) {
        // job_events schema (v2.1):
        // 0 time (us), 1 missing info, 2 job ID, 3 event type, ...
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }

        long ts = parseLong(parts[0]);
        long jobId = parseLong(parts[2]);
        int eventType = (int) parseLong(parts[3]);

        return new JobEvent(ts, jobId, eventType);
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) {
            return 0L;
        }
        return Long.parseLong(s);
    }
}
