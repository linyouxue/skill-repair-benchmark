package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public long timestampUs;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestampUs, long jobId, int eventType) {
        this.timestampUs = timestampUs;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestampUs() {
        return timestampUs;
    }

    public long getTimestampMs() {
        return timestampUs / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    /**
     * Parse a single Google cluster trace job_event CSV line.
     * Expected columns (v2.x):
     * 0 time, 1 missing, 2 job_id, 3 event_type, ...
     */
    public static JobEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            throw new IllegalArgumentException("Invalid job event line (expected >= 4 columns): " + line);
        }

        long tsUs = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[3]);

        return new JobEvent(tsUs, jobId, eventType);
    }
}
