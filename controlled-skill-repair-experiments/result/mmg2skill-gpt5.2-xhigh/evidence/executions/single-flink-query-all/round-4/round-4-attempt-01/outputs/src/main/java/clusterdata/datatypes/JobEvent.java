package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal POJO for Google cluster job_events records.
 *
 * <p>CSV columns (v2.1):
 * <ol>
 *   <li>time (microseconds)</li>
 *   <li>missing info</li>
 *   <li>job ID</li>
 *   <li>event type</li>
 *   <li>... (unused)</li>
 * </ol>
 */
public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_EVICT = 2;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;
    public static final int EVENT_UPDATE_PENDING = 7;
    public static final int EVENT_UPDATE_RUNNING = 8;

    public long timestamp;
    public long jobId;
    public int eventType;

    // Required for Flink POJO.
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

    public boolean isTerminal() {
        return eventType == EVENT_FINISH
                || eventType == EVENT_FAIL
                || eventType == EVENT_KILL
                || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] fields = line.split(",", -1);
        if (fields.length < 4) {
            throw new IllegalArgumentException("Invalid job_events line: " + line);
        }

        long ts = Long.parseLong(fields[0]);
        long jobId = Long.parseLong(fields[2]);
        int eventType = Integer.parseInt(fields[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
