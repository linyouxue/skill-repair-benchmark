package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int SUBMIT = 0;
    public static final int SCHEDULE = 1;
    public static final int FAIL = 3;
    public static final int FINISH = 4;
    public static final int KILL = 5;
    public static final int LOST = 6;

    public long timestamp;
    public long jobId;
    public int eventType;

    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public long getJobId() {
        return jobId;
    }

    public boolean isTerminal() {
        return eventType == FAIL || eventType == FINISH || eventType == KILL || eventType == LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] fields = line.split(",", -1);
        if (fields.length < 4) {
            return null;
        }

        long ts = Long.parseLong(fields[0].trim());
        long jobId = Long.parseLong(fields[2].trim());
        int eventType = Integer.parseInt(fields[3].trim());

        return new JobEvent(ts, jobId, eventType);
    }
}
