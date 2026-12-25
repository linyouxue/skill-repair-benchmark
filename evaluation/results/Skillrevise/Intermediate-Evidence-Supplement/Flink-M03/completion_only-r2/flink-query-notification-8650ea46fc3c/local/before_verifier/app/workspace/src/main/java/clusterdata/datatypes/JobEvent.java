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
    public String userName;
    public int schedulingClass;
    public String jobName;
    public String logicalJobName;

    public JobEvent() {}

    public static JobEvent fromCsv(String line) {
        String[] f = line.split(",", -1);
        JobEvent e = new JobEvent();
        e.timestamp = parseLong(f[0]);
        e.missingInfo = f[1];
        e.jobId = parseLong(f[2]);
        e.eventType = (int) parseLong(f[3]);
        e.userName = f.length > 4 ? f[4] : "";
        e.schedulingClass = (int) parseLong(f.length > 5 ? f[5] : "");
        e.jobName = f.length > 6 ? f[6] : "";
        e.logicalJobName = f.length > 7 ? f[7] : "";
        return e;
    }

    private static long parseLong(String s) {
        if (s == null || s.isEmpty()) return 0L;
        return Long.parseLong(s);
    }

    @Override
    public String toString() {
        return "JobEvent(ts=" + timestamp + ", jobId=" + jobId + ", eventType=" + eventType + ")";
    }
}
