package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    private long timestampUs;
    private long jobId;
    private long taskIndex;
    private long machineId;
    private int eventType;

    // Flink POJO requires public no-arg constructor
    public TaskEvent() {}

    public TaskEvent(long timestampUs, long jobId, long taskIndex, long machineId, int eventType) {
        this.timestampUs = timestampUs;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
    }

    public long getTimestampUs() {
        return timestampUs;
    }

    public long getJobId() {
        return jobId;
    }

    public long getTaskIndex() {
        return taskIndex;
    }

    public long getMachineId() {
        return machineId;
    }

    public int getEventType() {
        return eventType;
    }

    public static TaskEvent fromCsv(String line) {
        // schema (v2.1):
        // 0 timestamp, 1 missing_info, 2 job_id, 3 task_index, 4 machine_id, 5 event_type, ...
        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            throw new IllegalArgumentException("Invalid task event line (expected >= 6 fields): " + line);
        }

        long ts = Long.parseLong(parts[0]);
        long jobId = Long.parseLong(parts[2]);
        long taskIndex = parts[3].isEmpty() ? -1L : Long.parseLong(parts[3]);
        long machineId = parts[4].isEmpty() ? -1L : Long.parseLong(parts[4]);
        int eventType = Integer.parseInt(parts[5]);
        return new TaskEvent(ts, jobId, taskIndex, machineId, eventType);
    }
}
