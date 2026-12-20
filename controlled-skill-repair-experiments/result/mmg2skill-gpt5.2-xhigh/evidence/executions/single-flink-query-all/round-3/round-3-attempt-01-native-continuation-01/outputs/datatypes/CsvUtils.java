package clusterdata.datatypes;

final class CsvUtils {

    private CsvUtils() {
    }

    static long parseLongField(String line, int fieldIndex) {
        int start = 0;
        int current = 0;
        int len = line.length();

        for (int i = 0; i <= len; i++) {
            if (i == len || line.charAt(i) == ',') {
                if (current == fieldIndex) {
                    return parseLong(line, start, i);
                }
                current += 1;
                start = i + 1;
            }
        }

        return 0L;
    }

    static int parseIntField(String line, int fieldIndex) {
        return (int) parseLongField(line, fieldIndex);
    }

    private static long parseLong(String s, int start, int end) {
        if (start >= end) {
            return 0L;
        }

        boolean neg = false;
        long value = 0L;

        int i = start;
        if (s.charAt(i) == '-') {
            neg = true;
            i += 1;
        }

        for (; i < end; i++) {
            char c = s.charAt(i);
            if (c < '0' || c > '9') {
                break;
            }
            value = value * 10 + (c - '0');
        }

        return neg ? -value : value;
    }
}
