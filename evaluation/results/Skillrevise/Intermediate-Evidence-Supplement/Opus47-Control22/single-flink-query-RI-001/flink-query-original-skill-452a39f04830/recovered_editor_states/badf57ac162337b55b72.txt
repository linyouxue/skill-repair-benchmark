package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    private static final long serialVersionUID = 1L;

    public long timestamp;
    public long jobId;
    public int taskIndex;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, int taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        if (line == null || line.isEmpty()) return null;
        String[] p = line.split(",", -1);
        if (p.length < 6) return null;
        try {
            long ts = Long.parseLong(p[0]);
            long jid = Long.parseLong(p[2]);
            int idx = p[3].isEmpty() ? 0 : Integer.parseInt(p[3]);
            int et = Integer.parseInt(p[5]);
            return new TaskEvent(ts, jid, idx, et);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    public long getTimestamp() { return timestamp; }
    public long getJobId() { return jobId; }
    public int getTaskIndex() { return taskIndex; }
    public int getEventType() { return eventType; }

    @Override
    public String toString() {
        return "TaskEvent(ts=" + timestamp + ",jobId=" + jobId
                + ",taskIndex=" + taskIndex + ",eventType=" + eventType + ")";
    }
}
