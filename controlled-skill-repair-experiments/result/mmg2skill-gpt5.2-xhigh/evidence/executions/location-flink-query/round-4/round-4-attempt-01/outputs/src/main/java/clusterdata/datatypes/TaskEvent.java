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
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isSubmit() {
        return eventType == SUBMIT;
    }

    public static TaskEvent fromCsvLine(String line) {
        String[] fields = line.split(",", -1);
        if (fields.length < 6) {
            return null;
        }

        long ts = Long.parseLong(fields[0].trim());
        long jobId = Long.parseLong(fields[2].trim());
        int eventType = Integer.parseInt(fields[5].trim());

        return new TaskEvent(ts, jobId, eventType);
    }
}
