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

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public long getEventTimeMillis() {
        return timestamp / 1000L;
    }

    @Override
    public String toString() {
        return "TaskEvent{ts=" + timestamp + ", jobId=" + jobId
                + ", taskIndex=" + taskIndex + ", eventType=" + eventType + "}";
    }

    public static TaskEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            return null;
        }
        try {
            long ts = Long.parseLong(f[0]);
            long jobId = Long.parseLong(f[2]);
            long taskIdx = f[3].isEmpty() ? -1L : Long.parseLong(f[3]);
            int et = Integer.parseInt(f[5]);
            return new TaskEvent(ts, jobId, taskIdx, et);
        } catch (NumberFormatException ex) {
            return null;
        }
    }
}
