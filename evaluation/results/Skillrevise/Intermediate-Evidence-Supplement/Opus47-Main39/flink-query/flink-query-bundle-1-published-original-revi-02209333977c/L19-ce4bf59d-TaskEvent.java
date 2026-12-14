package clusterdata.datatypes;

/**
 * Google cluster trace task-events row.
 *
 * CSV columns (per format.pdf):
 *   timestamp (microseconds), missing info, job ID, task index, machine ID,
 *   event type, user name, scheduling class, priority,
 *   CPU request, RAM request, disk request, different-machine constraint.
 */
public class TaskEvent {

    public static final int SUBMIT = 0;

    public long timestamp;
    public long jobId;
    public long taskIndex;
    public int eventType;

    public TaskEvent() {}

    public TaskEvent(long timestamp, long jobId, long taskIndex, int eventType) {
        this.timestamp = timestamp;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.eventType = eventType;
    }

    public static TaskEvent fromCsv(String line) {
        // Split with -1 to preserve empty trailing fields.
        String[] f = line.split(",", -1);
        if (f.length < 6) return null;
        try {
            long ts = Long.parseLong(f[0]);
            long jobId = Long.parseLong(f[2]);
            long taskIndex = f[3].isEmpty() ? -1L : Long.parseLong(f[3]);
            int type = Integer.parseInt(f[5]);
            return new TaskEvent(ts, jobId, taskIndex, type);
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
