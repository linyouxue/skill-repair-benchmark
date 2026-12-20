package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public long timestamp;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {}

    public JobEvent(
            long timestamp,
            String missingInfo,
            long jobId,
            int eventType,
            String user,
            int schedulingClass,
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

    public static JobEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] p = line.split(",", -1);
        if (p.length < 8) {
            throw new IllegalArgumentException("Invalid job event row, expected 8 columns: " + line);
        }

        long timestamp = parseLong(p[0], 0L);
        String missingInfo = p[1];
        long jobId = parseLong(p[2], -1L);
        int eventType = parseInt(p[3], -1);
        String user = p[4];
        int schedulingClass = parseInt(p[5], -1);
        String jobName = p[6];
        String logicalJobName = p[7];

        return new JobEvent(timestamp, missingInfo, jobId, eventType, user, schedulingClass, jobName, logicalJobName);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(s);
    }
}
