package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    // https://github.com/google/cluster-data/blob/master/ClusterData2011_2.md
    // Task event types (subset used here):
    // 0 = SUBMIT
    public static final int EVENT_SUBMIT = 0;

    private long timestampMicros;
    private long jobId;
    private long taskIndex;
    private int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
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

    public long getTaskIndex() {
        return taskIndex;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        // Format (task_events):
        // 0 time, 1 missing info, 2 job id, 3 task index, 4 machine id,
        // 5 event type, ... (remaining columns ignored)
        String[] f = line.split(",", -1);
        long ts = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        long taskIndex = Long.parseLong(f[3]);
        int eventType = Integer.parseInt(f[5]);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }
}
