package clusterdata.datatypes;

import java.io.Serializable;

public class JobEvent implements Serializable {

    public static final int EVENT_FAIL = 3;
    public static final int EVENT_FINISH = 4;
    public static final int EVENT_KILL = 5;
    public static final int EVENT_LOST = 6;

    public long timeMicros;
    public String missingInfo;
    public long jobId;
    public int eventType;
    public String user;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    @SuppressWarnings("unused")
    public JobEvent() {}

    public JobEvent(
            long timeMicros,
            String missingInfo,
            long jobId,
            int eventType,
            String user,
            int schedulingClass,
            String jobName,
            String logicalJobName) {
        this.timeMicros = timeMicros;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.jobName = jobName;
        this.logicalJobName = logicalJobName;
    }

    public long eventTime() {
        return timeMicros;
    }

    public boolean isTerminal() {
        return eventType == EVENT_FINISH
                || eventType == EVENT_KILL
                || eventType == EVENT_FAIL
                || eventType == EVENT_LOST;
    }

    public static JobEvent fromCsvLine(String line) {
        String[] f = split(line, 8);
        return new JobEvent(
                parseLong(f[0], 0L),
                emptyToNull(f[1]),
                parseLong(f[2], 0L),
                parseInt(f[3], -1),
                emptyToNull(f[4]),
                parseInt(f[5], 0),
                emptyToNull(f[6]),
                emptyToNull(f[7]));
    }

    private static String emptyToNull(String s) {
        return (s == null || s.isEmpty()) ? null : s;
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

    private static String[] split(String line, int expected) {
        String[] out = new String[expected];
        int field = 0;
        int start = 0;
        int len = line.length();
        for (int i = 0; i <= len && field < expected; i++) {
            if (i == len || line.charAt(i) == ',') {
                out[field++] = line.substring(start, i);
                start = i + 1;
            }
        }
        while (field < expected) {
            out[field++] = "";
        }
        return out;
    }
}
