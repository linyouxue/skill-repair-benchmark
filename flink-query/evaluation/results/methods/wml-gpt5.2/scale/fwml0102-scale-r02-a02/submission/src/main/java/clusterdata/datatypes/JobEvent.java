package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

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

    public static JobEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }
        String[] f = line.split(",", -1);
        if (f.length < 4) {
            return null;
        }

        long timestampMicros = parseLong(f[0], -1L);
        String missingInfo = f.length > 1 ? f[1] : "";
        long jobId = f.length > 2 ? parseLong(f[2], -1L) : -1L;
        int eventType = f.length > 3 ? parseInt(f[3], -1) : -1;
        String user = f.length > 4 ? f[4] : "";
        int schedulingClass = f.length > 5 ? parseInt(f[5], -1) : -1;
        String jobName = f.length > 6 ? f[6] : "";
        String logicalJobName = f.length > 7 ? f[7] : "";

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

    public boolean isTerminal() {
        return eventType == 3 || eventType == 4 || eventType == 5 || eventType == 6;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public void setTimestampMicros(long timestampMicros) {
        this.timestampMicros = timestampMicros;
    }

    public long getTimestampMs() {
        return timestampMicros / 1000L;
    }

    public String getMissingInfo() {
        return missingInfo;
    }

    public void setMissingInfo(String missingInfo) {
        this.missingInfo = missingInfo;
    }

    public long getJobId() {
        return jobId;
    }

    public void setJobId(long jobId) {
        this.jobId = jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public void setEventType(int eventType) {
        this.eventType = eventType;
    }

    public String getUser() {
        return user;
    }

    public void setUser(String user) {
        this.user = user;
    }

    public int getSchedulingClass() {
        return schedulingClass;
    }

    public void setSchedulingClass(int schedulingClass) {
        this.schedulingClass = schedulingClass;
    }

    public String getJobName() {
        return jobName;
    }

    public void setJobName(String jobName) {
        this.jobName = jobName;
    }

    public String getLogicalJobName() {
        return logicalJobName;
    }

    public void setLogicalJobName(String logicalJobName) {
        this.logicalJobName = logicalJobName;
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }
}
