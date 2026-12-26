package io.evalgate.common;

import java.util.List;
import java.util.function.Function;

public record Page<T>(List<T> items, String nextCursor) {
    public record Window(Long cursor, Integer limit) {
        public Window {
            if (cursor == null) cursor = 0L;
            if (limit == null) limit = 20;
            if (cursor < 0 || limit < 1 || limit > 100) throw Problem.invalid();
        }

        public int fetch() {
            return limit + 1;
        }

        public <T> Page<T> page(List<T> rows, Function<T, String> id) {
            if (rows.size() <= limit) return new Page<>(rows, null);
            return new Page<>(rows.subList(0, limit), id.apply(rows.get(limit - 1)));
        }
    }
}
