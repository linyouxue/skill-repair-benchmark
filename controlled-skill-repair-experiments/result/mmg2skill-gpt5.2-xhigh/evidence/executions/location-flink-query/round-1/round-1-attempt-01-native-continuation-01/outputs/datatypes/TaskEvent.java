package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

    public static final int EVENT_SUBMIT = 0;

    private long timestampMicros;
    private String missingInfo;
    private long jobId;
    private long taskIndex;
    private long machineId;
    private int eventType;
    private String user;
    private int schedulingClass;
    private int priority;
    private double cpuRequest;
    private double memoryRequest;
    private double diskRequest;
    private int differentMachinesConstraint;

    public TaskEvent() {
    }

    public TaskEvent(
            long timestampMicros,
            String missingInfo,
            long jobId,
            long taskIndex,
            long machineId,
            int eventType,
            String user,
            int schedulingClass,
            int priority,
            double cpuRequest,
            double memoryRequest,
            double diskRequest,
            int differentMachinesConstraint) {
        this.timestampMicros = timestampMicros;
        this.missingInfo = missingInfo;
        this.jobId = jobId;
        this.taskIndex = taskIndex;
        this.machineId = machineId;
        this.eventType = eventType;
        this.user = user;
        this.schedulingClass = schedulingClass;
        this.priority = priority;
        this.cpuRequest = cpuRequest;
        this.memoryRequest = memoryRequest;
        this.diskRequest = diskRequest;
        this.differentMachinesConstraint = differentMachinesConstraint;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public long getTimestampMillis() {
        return timestampMicros / 1000L;
    }

    public String getMissingInfo() {
        return missingInfo;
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

    public String getUser() {
        return user;
    }

    public int getSchedulingClass() {
        return schedulingClass;
    }

    public int getPriority() {
        return priority;
    }

    public double getCpuRequest() {
        return cpuRequest;
    }

    public double getMemoryRequest() {
        return memoryRequest;
    }

    public double getDiskRequest() {
        return diskRequest;
    }

    public int getDifferentMachinesConstraint() {
        return differentMachinesConstraint;
    }

    public void setTimestampMicros(long timestampMicros) {
        this.timestampMicros = timestampMicros;
    }

    public void setMissingInfo(String missingInfo) {
        this.missingInfo = missingInfo;
    }

    public void setJobId(long jobId) {
        this.jobId = jobId;
    }

    public void setTaskIndex(long taskIndex) {
        this.taskIndex = taskIndex;
    }

    public void setMachineId(long machineId) {
        this.machineId = machineId;
    }

    public void setEventType(int eventType) {
        this.eventType = eventType;
    }

    public void setUser(String user) {
        this.user = user;
    }

    public void setSchedulingClass(int schedulingClass) {
        this.schedulingClass = schedulingClass;
    }

    public void setPriority(int priority) {
        this.priority = priority;
    }

    public void setCpuRequest(double cpuRequest) {
        this.cpuRequest = cpuRequest;
    }

    public void setMemoryRequest(double memoryRequest) {
        this.memoryRequest = memoryRequest;
    }

    public void setDiskRequest(double diskRequest) {
        this.diskRequest = diskRequest;
    }

    public void setDifferentMachinesConstraint(int differentMachinesConstraint) {
        this.differentMachinesConstraint = differentMachinesConstraint;
    }


    public static TaskEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }

        String[] parts = line.split(",", -1);
        if (parts.length < 6) {
            return null;
        }

        long timestampMicros = parseLong(parts[0], 0L);
        String missingInfo = parts.length > 1 ? parts[1] : "";
        long jobId = parts.length > 2 ? parseLong(parts[2], -1L) : -1L;
        long taskIndex = parts.length > 3 ? parseLong(parts[3], -1L) : -1L;
        long machineId = parts.length > 4 ? parseLong(parts[4], -1L) : -1L;
        int eventType = parts.length > 5 ? parseInt(parts[5], -1) : -1;
        String user = parts.length > 6 ? parts[6] : "";
        int schedulingClass = parts.length > 7 ? parseInt(parts[7], 0) : 0;
        int priority = parts.length > 8 ? parseInt(parts[8], 0) : 0;
        double cpuRequest = parts.length > 9 ? parseDouble(parts[9], 0.0) : 0.0;
        double memoryRequest = parts.length > 10 ? parseDouble(parts[10], 0.0) : 0.0;
        double diskRequest = parts.length > 11 ? parseDouble(parts[11], 0.0) : 0.0;
        int differentMachinesConstraint = parts.length > 12 ? parseInt(parts[12], 0) : 0;

        return new TaskEvent(
                timestampMicros,
                missingInfo,
                jobId,
                taskIndex,
                machineId,
                eventType,
                user,
                schedulingClass,
                priority,
                cpuRequest,
                memoryRequest,
                diskRequest,
                differentMachinesConstraint);
    }

    private static long parseLong(String value, long defaultValue) {
        if (value == null || value.isEmpty()) {
            return defaultValue;
        }
        return Long.parseLong(value);
    }

    private static int parseInt(String value, int defaultValue) {
        if (value == null || value.isEmpty()) {
            return defaultValue;
        }
        return Integer.parseInt(value);
    }

    private static double parseDouble(String value, double defaultValue) {
        if (value == null || value.isEmpty()) {
            return defaultValue;
        }
        return Double.parseDouble(value);
    }
}
