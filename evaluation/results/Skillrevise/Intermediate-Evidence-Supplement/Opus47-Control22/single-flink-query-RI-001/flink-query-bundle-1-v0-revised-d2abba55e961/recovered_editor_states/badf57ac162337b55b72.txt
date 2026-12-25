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

    public static TaskEvent fromCsvLine(String line) {
        // CSV columns: 1=time, 2=missing, 3=jobId, 4=taskIndex, 5=machineId,
        //              6=eventType, 7=user, 8=schedClass, 9=priority, ...
        String[] parts = line.split(",", -1);
        if (parts.length < 6) return null;
        try {
            long time = Long.parseLong(parts[0]);
            long jobId = Long.parseLong(parts[2]);
            long taskIndex = parts[3].isEmpty() ? -1L : Long.parseLong(parts[3]);
            int eventType = Integer.parseInt(parts[5]);
            return new TaskEvent(time, jobId, taskIndex, eventType);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    @Override
    public String toString() {
        return "TaskEvent{" + timestamp + "," + jobId + "," + taskIndex + "," + eventType + "}";
    }
}
