package clusterdata.datatypes;

import java.io.Serializable;

/**
 * POJO for Google cluster trace task_events records.
 *
 * The raw dataset timestamps are in microseconds.
 */
public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    public long timestampMicros;
    public long timestampMillis;

    public String missingInfo;

    public long jobId;
    public long taskIndex;

    public Long machineId;
    public int eventType;

    public String user;
    public int schedulingClass;
    public int priority;

    public Double cpuRequest;
    public Double memoryRequest;
    public Double diskSpaceRequest;

    public Integer differentMachinesConstraint;

    // Flink POJO requirement.
    public TaskEvent() {}

    public boolean isSubmit() {
        return eventType == EVENT_SUBMIT;
    }

    public long getJobId() {
        return jobId;
    }

    public long getEventTimeMillis() {
        if (timestampMillis != 0L || timestampMicros == 0L) {
            return timestampMillis;
        }
        return timestampMicros / 1_000L;
    }

    public static TaskEvent fromCsvLine(String line) {
        // Columns (v2.1):
        // 0 time, 1 missing info, 2 job ID, 3 task index, 4 machine ID,
        // 5 event type, 6 user, 7 scheduling class, 8 priority,
        // 9 cpu request, 10 memory request, 11 disk space request,
        // 12 different machines constraint
        String[] p = line.split(",", -1);
        if (p.length < 6) {
            return null;
        }

        TaskEvent e = new TaskEvent();

        e.timestampMicros = parseLong(p, 0, 0L);
        e.timestampMillis = e.timestampMicros / 1_000L;

        e.missingInfo = getString(p, 1);

        e.jobId = parseLong(p, 2, 0L);
        e.taskIndex = parseLong(p, 3, 0L);

        e.machineId = parseNullableLong(p, 4);
        e.eventType = (int) parseLong(p, 5, 0L);

        e.user = getString(p, 6);
        e.schedulingClass = (int) parseLong(p, 7, 0L);
        e.priority = (int) parseLong(p, 8, 0L);

        e.cpuRequest = parseNullableDouble(p, 9);
        e.memoryRequest = parseNullableDouble(p, 10);
        e.diskSpaceRequest = parseNullableDouble(p, 11);

        e.differentMachinesConstraint = parseNullableInt(p, 12);

        return e;
    }

    private static String getString(String[] p, int idx) {
        if (idx >= p.length) {
            return null;
        }
        if (p[idx] == null || p[idx].isEmpty()) {
            return null;
        }
        return p[idx];
    }

    private static long parseLong(String[] p, int idx, long defaultVal) {
        if (idx >= p.length) {
            return defaultVal;
        }
        String s = p[idx];
        if (s == null || s.isEmpty()) {
            return defaultVal;
        }
        return Long.parseLong(s);
    }

    private static Long parseNullableLong(String[] p, int idx) {
        if (idx >= p.length) {
            return null;
        }
        String s = p[idx];
        if (s == null || s.isEmpty()) {
            return null;
        }
        return Long.parseLong(s);
    }

    private static Double parseNullableDouble(String[] p, int idx) {
        if (idx >= p.length) {
            return null;
        }
        String s = p[idx];
        if (s == null || s.isEmpty()) {
            return null;
        }
        return Double.parseDouble(s);
    }

    private static Integer parseNullableInt(String[] p, int idx) {
        if (idx >= p.length) {
            return null;
        }
        String s = p[idx];
        if (s == null || s.isEmpty()) {
            return null;
        }
        return Integer.parseInt(s);
    }
}
