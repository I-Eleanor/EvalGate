package io.evalgate.catalog;

import io.evalgate.common.Json;
import io.evalgate.common.Problem;
import java.util.*;

/** Closed metrics-v2 vocabulary shared by import, publication and callback verification. */
public final class Metrics {
    public static final String VERSION = "metrics-v2";

    private static void check(boolean ok) {
        if (!ok) throw Problem.invalid();
    }

    private static void name(Object key) {
        check(key instanceof String s && s.matches("[A-Za-z][A-Za-z0-9_]{0,31}") && !Json.sensitive(s)
                && !s.matches("(?i)script|url|headers|method|path|eval|command|credential|code|passed|verdict|outcome|success"));
    }

    private static void scalar(Object value) {
        check(Targets.scalar(value) || value instanceof String s
                && s.matches("[A-Za-z0-9 _.,!?，。！？一-龥-]{1,128}") && !s.isBlank()
                && !Json.sensitive(s) && !s.matches("(?i).*(bearer|sk-|[0-9]{7}).*"));
    }

    private static Map<?,?> object(Object value) {
        if (!(value instanceof Map<?,?> map) || map.isEmpty() || map.size() > 8) throw Problem.invalid();
        map.keySet().forEach(Metrics::name);
        return map;
    }

    public static void data(Object value) {
        object(value).values().forEach(v -> {
            if (v instanceof Map<?,?>) object(v).values().forEach(Metrics::scalar);
            else scalar(v);
        });
    }

    public static void validate(Map<String,Object> input, Map<String,Object> rules) {
        data(input);
        check(!input.values().stream().anyMatch(Map.class::isInstance));
        for (Object raw : object(rules).values()) {
            var rule = object(raw);
            name(rule.get("field"));
            Object value = rule.get("value");
            boolean near = "near-v1".equals(rule.get("op"));
            check(rule.keySet().equals(near ? Set.of("op","field","value","tolerance") : Set.of("op","field","value")));
            if (near) check(value instanceof Integer && rule.get("tolerance") instanceof Integer n && n >= 0);
            else if ("exact-v1".equals(rule.get("op"))) scalar(value);
            else {
                check("shape-v1".equals(rule.get("op")));
                object(value).values().forEach(t -> check(t instanceof String s && s.matches("integer|boolean|text")));
            }
        }
    }

    public static boolean matches(Map<?,?> rule, Object actual) {
        Object value = rule.get("value");
        return switch ((String) rule.get("op")) {
            case "exact-v1" -> value.equals(actual);
            case "near-v1" -> actual instanceof Integer n
                    && Math.abs(n.longValue() - (Integer)value) <= (Integer)rule.get("tolerance");
            case "shape-v1" -> {
                var schema = (Map<?,?>)value;
                yield actual instanceof Map<?,?> map && map.keySet().equals(schema.keySet())
                        && map.entrySet().stream().allMatch(e -> schema.get(e.getKey()).equals(
                        e.getValue() instanceof Integer ? "integer" : e.getValue() instanceof Boolean ? "boolean" : "text"));
            }
            default -> throw Problem.invalid();
        };
    }
}
