package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    // Job event types (subset used here):
    // 4 = FINISH
    public static final int EVENT_FINISH = 4;

    private long timestampMicros;
    private long jobId;
    private int eventType;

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
        return timestampMicros / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isFinish() {
        return eventType == EVENT_FINISH;
    }

    public static JobEvent fromCsvLine(String line) {
        // Format (job_events):
        // 0 time, 1 missing info, 2 job id, 3 event type, ... (remaining columns ignored)
        String[] f = line.split(",", -1);
        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
