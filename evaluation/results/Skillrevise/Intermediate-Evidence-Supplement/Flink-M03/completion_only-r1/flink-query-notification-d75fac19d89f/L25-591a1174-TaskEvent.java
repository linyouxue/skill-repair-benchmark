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

    public static TaskEvent parse(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            return null;
        }
        try {
            long ts = Long.parseLong(f[0]);
            long jobId = Long.parseLong(f[2]);
            long taskIndex = f[3].isEmpty() ? -1L : Long.parseLong(f[3]);
            int et = Integer.parseInt(f[5]);
            return new TaskEvent(ts, jobId, taskIndex, et);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    @Override
    public String toString() {
        return "TaskEvent(" + timestamp + "," + jobId + "," + taskIndex + "," + eventType + ")";
    }
}
