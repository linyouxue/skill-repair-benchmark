package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;
    public static final int EVENT_SCHEDULE = 1;
    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    private long timestampMicros;
    private String missingInfo;
    private long jobId;
    private int eventType;
    private String user;
    private int schedulingClass;
    private String jobName;
    private String logicalJobName;

    public JobEvent() {
    }

    public JobEvent(
            long timestampMicros,
            String missingInfo,
            long jobId,
            int eventType,
            String user,
            int schedulingClass,
            String jobName,
            String logicalJobName) {
        this.timestampMicros = timestampMicros;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.jobName = jobName;
        this.logicalJobName = logicalJobName;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1000L;
    }

    public String getMissingInfo() {
        return missingInfo;
    }

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public String getUser() {
        return user;
    }

    public int getSchedulingClass() {
        return schedulingClass;
    }

    public String getJobName() {
        return jobName;
    }

    public String getLogicalJobName() {
        return logicalJobName;
    }

    public void setTimestampMicros(long timestampMicros) {
        this.timestampMicros = timestampMicros;
    }

    public void setMissingInfo(String missingInfo) {
        this.missingInfo = missingInfo;
    }

    public void setJobId(long jobId) {
        this.jobId = jobId;
    }

    public void setEventType(int eventType) {
        this.eventType = eventType;
    }

    public void setUser(String user) {
        this.user = user;
    }

    public void setSchedulingClass(int schedulingClass) {
        this.schedulingClass = schedulingClass;
    }

    public void setJobName(String jobName) {
        this.jobName = jobName;
    }

    public void setLogicalJobName(String logicalJobName) {
        this.logicalJobName = logicalJobName;
    }


    public boolean isTerminal() {
        return eventType == EVENT_FAIL
                || eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] parts = line.split(",", -1);
        if (parts.length < 4) {
            return null;
        }

        long timestampMicros = parseLong(parts[0], 0L);
        String missingInfo = parts.length > 1 ? parts[1] : "";
        long jobId = parts.length > 2 ? parseLong(parts[2], -1L) : -1L;
        int eventType = parts.length > 3 ? parseInt(parts[3], -1) : -1;
        String user = parts.length > 4 ? parts[4] : "";
        int schedulingClass = parts.length > 5 ? parseInt(parts[5], 0) : 0;
        String jobName = parts.length > 6 ? parts[6] : "";
        String logicalJobName = parts.length > 7 ? parts[7] : "";

        return new JobEvent(
                timestampMicros,
                missingInfo,
                jobId,
                eventType,
                user,
                schedulingClass,
                jobName,
                logicalJobName);
    }

    private static long parseLong(String value, long defaultValue) {
        if (value == null || value.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(value);
    }

    private static int parseInt(String value, int defaultValue) {
        if (value == null || value.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(value);
    }
}
