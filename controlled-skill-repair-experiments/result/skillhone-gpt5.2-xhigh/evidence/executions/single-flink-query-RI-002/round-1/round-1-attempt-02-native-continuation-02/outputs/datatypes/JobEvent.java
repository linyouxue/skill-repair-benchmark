package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public enum EventType {
        SUBMIT(0),
        SCHEDULE(1),
        FAIL(3),
        FINISH(4),
        KILL(5);

        public final int code;

        EventType(int code) {
            this.code = code;
        }
    }

    public long timestampMicros;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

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
            String logicalJobName
    ) {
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

    public long getJobId() {
        return jobId;
    }

    public int getEventType() {
        return eventType;
    }

    public boolean isTerminal() {
        return eventType == EventType.FAIL.code
                || eventType == EventType.FINISH.code
                || eventType == EventType.KILL.code;
    }

    public static JobEvent fromCsv(String line) {
        String[] parts = line.split(",", -1);

        long timestampMicros = parseLong(parts, 0, 0L);
        String missingInfo = getString(parts, 1);
        long jobId = parseLong(parts, 2, 0L);
        int eventType = parseInt(parts, 3, -1);
        String user = getString(parts, 4);
        int schedulingClass = parseInt(parts, 5, 0);
        String jobName = getString(parts, 6);
        String logicalJobName = getString(parts, 7);

        return new JobEvent(
                timestampMicros,
                missingInfo,
                jobId,
                eventType,
                user,
                schedulingClass,
                jobName,
                logicalJobName
        );
    }

    private static String getString(String[] parts, int idx) {
        if (idx >= parts.length) {
            return "";
        }
        return parts[idx];
    }

    private static long parseLong(String[] parts, int idx, long defaultVal) {
        if (idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static int parseInt(String[] parts, int idx, int defaultVal) {
        if (idx >= parts.length) {
            return defaultVal;
        }
        String s = parts[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Integer.parseInt(s);
    }
}
