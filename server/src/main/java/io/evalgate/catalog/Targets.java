package io.evalgate.catalog;

import io.evalgate.common.Json;
import io.evalgate.common.Problem;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

@Component
public class Targets {
    public static final String HTTP = "http-v1";
    public record Target(String host, String credentialRef, String deployment, int timeoutMs) {}
    public record Fixture(List<String> versions, String hash, String ref, Map<String,Sample> cases) {}
    public record Sample(Map<String,Object> input, Map<String,Object> expected,
                         Map<String,Object> rules, List<String> facts) {}

    private final Map<String,Map<String,Object>> options = new TreeMap<>();
    private final Map<String,Fixture> fixtures;
    private record Environment(String host, String credentialRef, int timeoutMs) {}
    private final Map<String,Environment> environments = new HashMap<>();

    private final Set<String> studies = new HashSet<>();

    String comparisonScope(String base, String candidate) {
        if ("fixture".equals(base) && "fixture".equals(candidate)) return "FIXTURE_LABEL";
        var environment = environments.get(base);
        if (environment == null || !environment.equals(environments.get(candidate))
                || studies.contains(base) != studies.contains(candidate)) return "ENVIRONMENT_MISMATCH";
        return studies.contains(base) ? "STUDY_REPLAY" : "HTTP_DEPLOYMENT";
    }

    Targets(Json json, @Value("${evalgate.targets:}") String file,
            @Value("${evalgate.fixtures:fixtures.json}") String samples) throws IOException {
        var mapper = json.mapper();
        fixtures = mapper.readValue(new ClassPathResource(samples).getContentAsByteArray(),
                new tools.jackson.core.type.TypeReference<Map<String,Fixture>>() {});
        if (file.isBlank()) return;
        Map<String,Target> targets = mapper.readValue(Files.readAllBytes(Path.of(file)),
                new tools.jackson.core.type.TypeReference<>() {});
        targets.forEach((ref,t) -> {
            if (!ref.matches(Catalog.KEY) || ref.equals("fixture") || !t.host.matches("eg-[a-z0-9-]{1,48}")
                    || !t.credentialRef.matches("EG_TARGET_[A-Z0-9_]{1,40}")
                    || !t.deployment.matches(Catalog.KEY) || t.timeoutMs < 100 || t.timeoutMs > 10000)
                throw new IllegalArgumentException("Invalid HTTP target");
            if (Set.of("study-a","study-b").contains(t.deployment)) studies.add(ref);
            environments.put(ref, new Environment(t.host,t.credentialRef,t.timeoutMs));
            options.put(ref, Map.of("contract",HTTP,"deployment",t.deployment,"mappingHash",
                    json.hash(List.of(t.host,t.credentialRef,t.deployment,t.timeoutMs)),
                    "timeoutMs",t.timeoutMs,"replay","NEVER"));
        });
    }

    public Map<String,Map<String,Object>> options() { return Collections.unmodifiableMap(options); }

    public Fixture fixture(String key) {
        var fixture = fixtures.get(key);
        if (fixture == null) throw Problem.invalid();
        return fixture;
    }

    Map<String,Object> freeze(String key, Catalog.Version v) {
        var config = v.configSnapshot();
        if (HTTP.equals(key)) {
            var target = options.get(v.targetRef());
            if (!config.equals(target) || !v.label().matches(Catalog.KEY)) throw Problem.invalid();
            return target;
        }
        Fixture f = fixture(key);
        if (!"fixture".equals(v.targetRef()) || !f.versions.contains(v.label())
                || !"fixture-v1".equals(config.get("commit"))
                || !v.label().equals(config.getOrDefault("label",v.label()))
                || !Set.of("label","commit").containsAll(config.keySet())) throw Problem.invalid();
        return Map.of("label",v.label(),"commit","fixture-v1","fixtureHash",f.hash);
    }

    public static boolean scalar(Object value) {
        return value instanceof Integer || value instanceof Boolean;
    }

    static void fields(Map<String,Object> fields) {
        if (fields.isEmpty() || fields.size()>32) throw Problem.invalid();
        fields.forEach((name,value) -> {
            if (!name.matches("[a-zA-Z][a-zA-Z0-9_]{0,31}") || !scalar(value)
                    || name.matches("(?i)script|url|headers|method|path|eval|command|credential|code"))
                throw Problem.invalid();
        });
    }

    public void validate(String key, String rules, Catalog.Scenario c) {
        if (HTTP.equals(key)) {
            if (!c.fixtureRef().equals("none")) throw Problem.invalid();
            if (Rag.VERSION.equals(rules)) {
                if (Json.sensitive(c.caseKey())) throw Problem.invalid();
                Rag.validate(c.input(),c.expected());
                return;
            }
            if (Trajectory.VERSION.equals(rules)) {
                if (Json.sensitive(c.caseKey())) throw Problem.invalid();
                Trajectory.validate(c.input(),c.expected());
                return;
            }
            if (Metrics.VERSION.equals(rules)) {
                if (Json.sensitive(c.caseKey())) throw Problem.invalid();
                Metrics.validate(c.input(),c.expected());
                return;
            }
            if (!rules.equals("equals-v1")) throw Problem.invalid();
            fields(c.input());
            fields(c.expected());
        } else {
            var f = fixture(key);
            var sample = f.cases.get(c.caseKey());
            if (!rules.equals("r1") || !f.ref.equals(c.fixtureRef()) || sample == null
                    || !sample.input.equals(c.input()) || !sample.expected.equals(c.expected())) throw Problem.invalid();
        }
    }
}
