package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timestampUs;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestampUs, long jobId, int eventType) {
        this.timestampUs = timestampUs;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsv(String line) {
        // job_events schema (relevant fields):
        // 0 timestamp, 2 job_id, 3 event_type
        String[] parts = line.split(",", -1);
        long ts = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[3]);
        return new JobEvent(ts, jobId, eventType);
    }

    public static boolean isTerminalEventType(int eventType) {
        return eventType == EVENT_FAIL
                || eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_LOST;
    }
}
