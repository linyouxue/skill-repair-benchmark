package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {
    public static final int EVENT_SUBMIT = 0;

    public long timestampMicros;
    public long jobId;
    public int taskIndex;
    public long machineId;
    public int eventType;

    public TaskEvent() {
    }

    public TaskEvent(long timestampMicros, long jobId, int taskIndex, long machineId, int eventType) {
        this.timestampMicros = timestampMicros;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public long timestampMillis() {
        return timestampMicros / 1000L;
    }

    public static TaskEvent fromCsvLine(String line) {
        // task_events schema (v2.1):
        // time, missing_info, job_id, task_index, machine_id, event_type, user, scheduling_class, priority,
        // cpu_request, memory_request, disk_request, different_machines_constraint
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: expected >= 6 fields");
        }

        long ts = parseLong(f[0], 0L);
        long jobId = parseLong(f[2], -1L);
        int taskIndex = (int) parseLong(f[3], 0L);
        long machineId = f.length > 4 ? parseLong(f[4], -1L) : -1L;
        int eventType = (int) parseLong(f[5], -1L);
        return new TaskEvent(ts, jobId, taskIndex, machineId, eventType);
    }

    private static long parseLong(String s, long defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(s);
    }
}
