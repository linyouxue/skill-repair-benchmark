package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public long timestampMicros;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1_000L;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isSubmit() {
        // SUBMIT in task_events is event_type=0.
        return eventType == 0;
    }

    public static TaskEvent fromCsvLine(String line) {
        // task_events schema (v2.1) has 13 columns. We only need a subset:
        // 0: time (microseconds)
        // 2: job ID
        // 3: task index
        // 5: event type
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            return null;
        }

        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        long taskIndex = Long.parseLong(f[3]);
        int eventType = Integer.parseInt(f[5]);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }
}
