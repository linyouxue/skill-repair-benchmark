package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a record from the Google cluster {@code job_events} table.
 */
public class JobEvent implements Serializable {

    public long timestampMicros;
    public long jobId;
    public int eventType;

    // Flink POJO requirement.
    public JobEvent() {}

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    /**
     * Parses a single CSV line from {@code job_events}.
     *
     * <p>Expected columns (v2.1):
     * timestamp, missing_info, job_id, event_type, user, scheduling_class,
     * job_name, logical_job_name
     */
    public static JobEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        long ts = parseLong(parts[0], -1L);
        long jobId = parseLong(parts[2], -1L);
        int eventType = (int) parseLong(parts[3], -1L);

        if (ts < 0 || jobId < 0 || eventType < 0) {
            return null;
        }
        return new JobEvent(ts, jobId, eventType);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }
}
