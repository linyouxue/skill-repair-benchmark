package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestampUs;
    public long jobId;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestampUs, long jobId, int eventType) {
        this.timestampUs = timestampUs;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        // task_events schema (relevant fields):
        // 0 timestamp, 2 job_id, 5 event_type
        String[] parts = line.split(",", -1);
        long ts = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        int eventType = Integer.parseInt(parts[5]);
        return new TaskEvent(ts, jobId, eventType);
    }
}
