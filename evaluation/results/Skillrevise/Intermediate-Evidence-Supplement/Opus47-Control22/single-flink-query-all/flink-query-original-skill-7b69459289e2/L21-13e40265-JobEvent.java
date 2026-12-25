package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Represents a single job event from the Google cluster-usage trace.
 * Fields follow the job_events schema (8 columns).
 */
public class JobEvent implements Serializable {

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
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {}

    public JobEvent(long timestamp, long jobId, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.eventType = eventType;
    }

    public static JobEvent fromCsv(String line) {
        if (line == null || line.isEmpty()) return null;
        String[] f = line.split(",", -1);
        if (f.length < 4) return null;
        try {
            JobEvent j = new JobEvent();
            j.timestamp = Long.parseLong(f[0].trim());
            j.missingInfo = f[1];
            j.jobId = Long.parseLong(f[2].trim());
            j.eventType = Integer.parseInt(f[3].trim());
            if (f.length > 4) j.user = f[4];
            if (f.length > 5 && !f[5].isEmpty()) j.schedulingClass = Integer.parseInt(f[5].trim());
            if (f.length > 6) j.jobName = f[6];
            if (f.length > 7) j.logicalJobName = f[7];
            return j;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    @Override
    public String toString() {
        return "JobEvent{ts=" + timestamp + ", jobId=" + jobId + ", eventType=" + eventType + "}";
    }
}
