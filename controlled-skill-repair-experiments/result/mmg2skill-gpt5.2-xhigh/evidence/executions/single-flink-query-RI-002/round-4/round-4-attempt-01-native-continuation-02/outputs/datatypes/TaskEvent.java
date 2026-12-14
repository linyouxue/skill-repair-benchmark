package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int EVICT = 2;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;
    public static final int UPDATE_PENDING = 7;
    public static final int UPDATE_RUNNING = 8;

    public long timestampUs;
    public long timestampMs;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestampMs, long jobId, long taskIndex, int eventType) {
        this.timestampUs = timestampMs * 1000L;
        this.timestampMs = timestampMs;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] parts = line.split(",", -1);
        long timestampUs = parseLong(parts, 0);
        long jobId = parseLong(parts, 2);
        long taskIndex = parseLong(parts, 3);
        int eventType = parseInt(parts, 5);

        TaskEvent event = new TaskEvent();
        event.timestampUs = timestampUs;
        event.timestampMs = timestampUs / 1000L;
        event.jobId = jobId;
        event.taskIndex = taskIndex;
        event.eventType = eventType;
        return event;
    }

    private static long parseLong(String[] parts, int idx) {
        if (idx >= parts.length) {
            return -1L;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return -1L;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] parts, int idx) {
        if (idx >= parts.length) {
            return -1;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return -1;
        }
        return Integer.parseInt(s);
    }
}
