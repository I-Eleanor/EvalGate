package io.evalgate.common;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Map;

import org.springframework.stereotype.Component;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.SerializationFeature;

@Component
public record Json(ObjectMapper mapper) {
    public void decode(Map<String,Object> row, String... fields) {
        for (String field : fields) {
            row.computeIfPresent(field, (key, value) -> mapper.readTree(value.toString()));
        }
    }

    public String encode(Object value) {
        return mapper.writer().with(SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS).writeValueAsString(value);
    }

    public String hash(Object value) {
        try {
            byte[] bytes = encode(value).getBytes(StandardCharsets.UTF_8);
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException(impossible);
        }
    }

    public String snapshot(Map<String, Object> data) {
        String json = encode(data);
        if (json.getBytes(StandardCharsets.UTF_8).length > 65536) throw Problem.invalid();
        check(data, 0);
        return json;
    }

    private static final String SECRET = "(password|secret|apikey|accesskey|token|authorization|cookie|privatekey)";

    // Import names are new public identifiers. Check the entire name, including prefixes.
    public static boolean sensitive(String name) {
        return name.replaceAll("[^A-Za-z]", "").matches("(?i).*" + SECRET + ".*");
    }

    private void check(Object value, int depth) {
        if (depth > 32) throw Problem.invalid();
        if (value instanceof Map<?, ?> map) {
            map.forEach((key, child) -> {
                if (key.toString().replaceAll("[^A-Za-z]", "").matches("(?i).*" + SECRET))
                    throw Problem.invalid();
                check(child, depth + 1);
            });
        } else if (value instanceof Iterable<?> array) {
            array.forEach(child -> check(child, depth + 1));
        }
    }
}
