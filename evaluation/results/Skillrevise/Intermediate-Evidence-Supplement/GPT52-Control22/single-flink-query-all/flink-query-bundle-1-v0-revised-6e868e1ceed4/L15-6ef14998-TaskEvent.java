package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    public static final int EVENT_SUBMIT = 0;

    public final long timestampMicros;
    public final long jobId;
    public final long taskIndex;
    public final int eventType;

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        // task_events schema (v2.1):
        // time, missing info, job ID, task index, machine ID, event type, ...
        String[] f = line.split(",", -1);
        long ts = parseLong(f, 0, 0L);
        long jobId = parseLong(f, 2, -1L);
        long taskIndex = parseLong(f, 3, -1L);
        int eventType = (int) parseLong(f, 5, -1L);
        return new TaskEvent(ts, jobId, taskIndex, eventType);
    }

    private static long parseLong(String[] f, int idx, long defaultVal) {
        if (idx < 0 || idx >= f.length) {
            return defaultVal;
        }
        String s = f[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }
}
