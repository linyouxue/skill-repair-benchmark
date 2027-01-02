package clusterdata.datatypes;

import java.io.Serializable;

public class TaskEvent implements Serializable {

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
    private double diskSpaceRequest;
    private int differentMachines;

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
            double diskSpaceRequest,
            int differentMachines) {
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
        this.diskSpaceRequest = diskSpaceRequest;
        this.differentMachines = differentMachines;
    }

    public static TaskEvent fromCsvLine(String line) {
        if (line == null || line.isEmpty()) {
            return null;
        }
        String[] f = line.split(",", -1);
        if (f.length < 6) {
            return null;
        }

        long timestampMicros = parseLong(f[0], -1L);
        String missingInfo = f.length > 1 ? f[1] : "";
        long jobId = f.length > 2 ? parseLong(f[2], -1L) : -1L;
        long taskIndex = f.length > 3 ? parseLong(f[3], -1L) : -1L;
        long machineId = f.length > 4 ? parseLong(f[4], -1L) : -1L;
        int eventType = f.length > 5 ? parseInt(f[5], -1) : -1;
        String user = f.length > 6 ? f[6] : "";
        int schedulingClass = f.length > 7 ? parseInt(f[7], -1) : -1;
        int priority = f.length > 8 ? parseInt(f[8], -1) : -1;
        double cpuRequest = f.length > 9 ? parseDouble(f[9], 0.0d) : 0.0d;
        double memoryRequest = f.length > 10 ? parseDouble(f[10], 0.0d) : 0.0d;
        double diskSpaceRequest = f.length > 11 ? parseDouble(f[11], 0.0d) : 0.0d;
        int differentMachines = f.length > 12 ? parseInt(f[12], 0) : 0;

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
                diskSpaceRequest,
                differentMachines);
    }

    public boolean isSubmit() {
        return eventType == 0;
    }

    public long getTimestampMicros() {
        return timestampMicros;
    }

    public void setTimestampMicros(long timestampMicros) {
        this.timestampMicros = timestampMicros;
    }

    public long getTimestampMs() {
        return timestampMicros / 1000L;
    }

    public String getMissingInfo() {
        return missingInfo;
    }

    public void setMissingInfo(String missingInfo) {
        this.missingInfo = missingInfo;
    }

    public long getJobId() {
        return jobId;
    }

    public void setJobId(long jobId) {
        this.jobId = jobId;
    }

    public long getTaskIndex() {
        return taskIndex;
    }

    public void setTaskIndex(long taskIndex) {
        this.taskIndex = taskIndex;
    }

    public long getMachineId() {
        return machineId;
    }

    public void setMachineId(long machineId) {
        this.machineId = machineId;
    }

    public int getEventType() {
        return eventType;
    }

    public void setEventType(int eventType) {
        this.eventType = eventType;
    }

    public String getUser() {
        return user;
    }

    public void setUser(String user) {
        this.user = user;
    }

    public int getSchedulingClass() {
        return schedulingClass;
    }

    public void setSchedulingClass(int schedulingClass) {
        this.schedulingClass = schedulingClass;
    }

    public int getPriority() {
        return priority;
    }

    public void setPriority(int priority) {
        this.priority = priority;
    }

    public double getCpuRequest() {
        return cpuRequest;
    }

    public void setCpuRequest(double cpuRequest) {
        this.cpuRequest = cpuRequest;
    }

    public double getMemoryRequest() {
        return memoryRequest;
    }

    public void setMemoryRequest(double memoryRequest) {
        this.memoryRequest = memoryRequest;
    }

    public double getDiskSpaceRequest() {
        return diskSpaceRequest;
    }

    public void setDiskSpaceRequest(double diskSpaceRequest) {
        this.diskSpaceRequest = diskSpaceRequest;
    }

    public int getDifferentMachines() {
        return differentMachines;
    }

    public void setDifferentMachines(int differentMachines) {
        this.differentMachines = differentMachines;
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

    private static int parseInt(String s, int defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }

    private static double parseDouble(String s, double defaultValue) {
        if (s == null || s.isEmpty()) {
            return defaultValue;
        }
        try {
            return Double.parseDouble(s);
        } catch (NumberFormatException e) {
            return defaultValue;
        }
    }
}
