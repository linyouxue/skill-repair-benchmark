package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int SUBMIT = 0;

    public long timestampMs;
    public long timestampMicros;
    public long jobId;
    public int taskIndex;
    public long machineId;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampMicros, long jobId, int taskIndex, long machineId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.timestampMs = timestampMicros / 1000L;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        long tsMicros = parseLong(parts[0], -1L);
        long jobId = parseLong(parts[2], -1L);
        int taskIndex = (int) parseLong(parts[3], -1L);
        long machineId = parseLong(parts[4], -1L);
        int eventType = (int) parseLong(parts[5], -1L);

        if (tsMicros < 0 || jobId < 0 || eventType < 0) {
            return null;
        }

        return new TaskEvent(tsMicros, jobId, taskIndex, machineId, eventType);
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
}
