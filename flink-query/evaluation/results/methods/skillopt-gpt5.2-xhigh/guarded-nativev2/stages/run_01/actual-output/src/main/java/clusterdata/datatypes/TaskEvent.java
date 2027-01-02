package clusterdata.datatypes;

import java.io.Serializable;

/**
 * Minimal representation of a Google cluster trace task event.
 *
 * <p>The trace timestamps are microseconds; this class also exposes the derived
 * millisecond timestamp via {@link #timestamp} for Flink event-time operations.
 */
public class TaskEvent implements Serializable {

    /** Milliseconds (derived from {@link #timestampMicros}). */
    public long timestamp;

    /** Original trace timestamp in microseconds. */
    public long timestampMicros;

    public long jobId;
    public long taskIndex;
    public int eventType;

    // Required by Flink POJO serializer.
    public TaskEvent() {}

    public TaskEvent(long timestampMicros, long jobId, long taskIndex, int eventType) {
        this.timestampMicros = timestampMicros;
        this.timestamp = timestampMicros / 1000L;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsvLine(String line) {
        // task_events schema (v2.1):
        // 0 time, 1 missing info, 2 job ID, 3 task index, 4 machine ID,
        // 5 event type, ...
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            throw new IllegalArgumentException("Invalid task event line: " + line);
        }

        long tsMicros = Long.parseLong(f[0]);
        long jobId = Long.parseLong(f[2]);
        long taskIndex = Long.parseLong(f[3]);
        int eventType = Integer.parseInt(f[5]);
        return new TaskEvent(tsMicros, jobId, taskIndex, eventType);
    }
}
