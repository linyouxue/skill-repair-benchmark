package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public long timestamp; // microseconds
    public long jobId;
    public int eventType;

    public JobEvent() {
    }

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public boolean isTerminal() {
        // In the ClusterData 2011 trace, job terminal events include FINISH (4), KILL (5), and others.
        return eventType >= 4;
    }

    public static JobEvent fromCsvLine(String line) {
        // job_events format (v2.1):
        // time, missing info, job ID, event type, user, scheduling class, job name, logical job name
        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }

        long timestampMicros = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[3]);

        return new JobEvent(timestampMicros, jobId, eventType);
    }
}
