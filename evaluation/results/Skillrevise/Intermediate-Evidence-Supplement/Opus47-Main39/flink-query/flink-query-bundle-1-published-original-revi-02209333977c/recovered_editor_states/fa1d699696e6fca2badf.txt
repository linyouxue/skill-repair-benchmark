package clusterdata.datatypes;

/**
 * Google cluster trace job-events row.
 *
 * CSV columns (per format.pdf):
 *   timestamp (microseconds), missing info, job ID, event type,
 *   user name, scheduling class, job name, logical job name.
 */
public class JobEvent {

    // Event type codes from format.pdf.
    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;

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
        String[] f = line.split(",", -1);
        if (f.length < 4) return null;
        try {
            long ts = Long.parseLong(f[0]);
            long jobId = Long.parseLong(f[2]);
            int type = Integer.parseInt(f[3]);
            return new JobEvent(ts, jobId, type);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    public boolean isTerminal() {
        return eventType == EVICT || eventType == FAIL || eventType == FINISH
                || eventType == KILL || eventType == LOST;
    }
}
