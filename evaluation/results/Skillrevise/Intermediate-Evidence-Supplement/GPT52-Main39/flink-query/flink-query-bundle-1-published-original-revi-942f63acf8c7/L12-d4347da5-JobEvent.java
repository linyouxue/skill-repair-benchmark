package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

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

    public void setTimestampMicros(long timestampMicros) {
        this.timestampMicros = timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1000L;
    }

    public long getJobId() {
        return jobId;
    }

    public void setJobId(long jobId) {
        this.jobId = jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public void setEventType(int eventType) {
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        // From the clusterdata schema: FINISH(4), KILL(5), FAIL(3), LOST(6)
        return eventType == 4 || eventType == 5 || eventType == 3 || eventType == 6;
    }

    public static JobEvent fromCsvLine(String line) {
        // Job events schema (v2.1):
        // 0 timestamp (micros), 1 missing info, 2 job id, 3 event type, ...
        String[] f = line.split(",", -1);
        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
