package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public long timestampMicros;
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestampMicros, long jobId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isTerminal() {
        // According to the cluster-usage trace format, terminal job events include FAIL, FINISH, KILL.
        return eventType == 3 || eventType == 4 || eventType == 5;
    }

    public static JobEvent fromCsvLine(String line) {
        // job_events schema (v2.1) has 8 columns. We only need a subset:
        // 0: time (microseconds)
        // 2: job ID
        // 3: event type
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            return null;
        }

        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        return new JobEvent(ts, jobId, eventType);
    }
}
