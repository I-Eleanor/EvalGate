package io.evalgate.common;

public class Problem extends RuntimeException {
    final int status;
    final String code;

    public Problem(int status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public static Problem invalid() {
        return new Problem(400, "INVALID_REQUEST", "请检查字段格式、数量和大小");
    }

    public static <T> T require(T value) {
        if (value == null) throw new Problem(404, "NOT_FOUND", "资源不存在");
        return value;
    }
}
