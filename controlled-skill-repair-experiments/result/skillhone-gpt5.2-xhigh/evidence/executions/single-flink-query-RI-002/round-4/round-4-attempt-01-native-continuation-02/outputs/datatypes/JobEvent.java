package clusterdata.datatypes;

import java.io.Serializable;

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
    public Integer schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {
    }

    public JobEvent(long timestamp,
                    String missingInfo,
                    long jobId,
                    int eventType,
                    String user,
                    Integer schedulingClass,
                    String jobName,
                    String logicalJobName) {
        this.timestamp = timestamp;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.jobName = jobName;
        this.logicalJobName = logicalJobName;
    }

    public long getTimestamp() {
        return timestamp;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isFinished() {
        return eventType == FINISH;
    }

    public boolean isTerminal() {
        return eventType == FINISH || eventType == FAIL || eventType == KILL || eventType == LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            throw new IllegalArgumentException("Invalid job event line: " + line);
        }

        long timestamp = Long.parseLong(f[0]);
        String missingInfo = emptyToNull(f[1]);
        long jobId = Long.parseLong(f[2]);
        int eventType = Integer.parseInt(f[3]);
        String user = f.length > 4 ? emptyToNull(f[4]) : null;
        Integer schedulingClass = parseIntOrNull(f, 5);
        String jobName = f.length > 6 ? emptyToNull(f[6]) : null;
        String logicalJobName = f.length > 7 ? emptyToNull(f[7]) : null;

        return new JobEvent(timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static String emptyToNull(String s) {
        return s == null || s.isEmpty() ? null : s;
    }

    private static Integer parseIntOrNull(String[] f, int idx) {
        if (idx >= f.length || f[idx] == null || f[idx].isEmpty()) {
            return null;
        }
        return Integer.parseInt(f[idx]);
    }
}
