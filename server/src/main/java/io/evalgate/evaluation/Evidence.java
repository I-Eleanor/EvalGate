package io.evalgate.evaluation;

import io.evalgate.catalog.Targets;
import io.evalgate.catalog.Metrics;
import io.evalgate.catalog.Trajectory;
import io.evalgate.catalog.Rag;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import io.evalgate.common.Json;
import io.evalgate.common.Problem;
import java.util.*;

final class Evidence {
    private static void require(boolean valid) {
        if (!valid) throw Problem.invalid();
    }

    private static boolean signature(String key, String payload, Object proof) {
        if (!(proof instanceof String hex) || !hex.matches("[0-9a-f]{64}")) return false;
        try {
            var mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return MessageDigest.isEqual(mac.doFinal(payload.getBytes(StandardCharsets.UTF_8)), HexFormat.of().parseHex(hex));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    static Map<String,Boolean> verify(Json json, Targets targets, Map<String,Object> snapshot, AttemptApi.Result result, String observerKey) {
        var evidence = result.evidence();
        var identity = Set.of("adapterKey","caseKey","version","fixtureRef","rulesVersion","targetRef",
                "traceId","taskId","attemptId","fingerprint","isolationId");
        for (String field : identity)
            require(snapshot.get(field).equals(evidence.get(field)));
        String key = snapshot.get("adapterKey").toString();
        Map<String,Object> config = json.mapper().convertValue(snapshot.get("configSnapshot"),
                new tools.jackson.core.type.TypeReference<>() {});
        require(json.hash(List.of(key,snapshot.get("targetRef"),config)).equals(evidence.get("fingerprint")));
        for (String field : List.of("inputs","expected")) {
            Map<String,Object> values = json.mapper().convertValue(snapshot.get(field),
                    new tools.jackson.core.type.TypeReference<>() {});
            require(json.hash(values).equals(evidence.get(field.equals("inputs") ? "inputHash" : "expectedHash")));
        }
        if (!(evidence.get("facts") instanceof Map<?,?> facts) || facts.isEmpty()) throw Problem.invalid();
        Map<String,Object> rules;
        boolean http = Targets.HTTP.equals(key);
        if (http) {
            var allowed = new HashSet<>(identity);
            allowed.addAll(List.of("source","facts","inputHash","expectedHash","fixtureHash"));
            require(evidence.keySet().equals(allowed));
            require("HTTP".equals(evidence.get("source")) && json.hash(config).equals(evidence.get("fixtureHash")));
            require(config.get("deployment").equals(facts.get("deployment")) && Integer.valueOf(200).equals(facts.get("status")));
            require(snapshot.get("isolationId").equals(facts.get("receipt")));
            rules = json.mapper().convertValue(snapshot.get("expected"),new tools.jackson.core.type.TypeReference<>() {});
            boolean trajectory = Trajectory.VERSION.equals(snapshot.get("rulesVersion"));
            boolean rag = Rag.VERSION.equals(snapshot.get("rulesVersion"));
            if (rag || trajectory || Metrics.VERSION.equals(snapshot.get("rulesVersion"))) {
                require(facts.keySet().equals(Set.of("deployment","receipt","status","output","proof")));
                require(facts.get("output") instanceof Map<?,?>);
                var output = (Map<?,?>)facts.get("output");
                require(json.encode(output).getBytes(StandardCharsets.UTF_8).length <= (trajectory ? 12288 : 4096));
                require(observerKey.matches("[A-Za-z0-9_-]{32,128}"));
                var signed = List.of(snapshot.get("rulesVersion"), facts.get("deployment"),facts.get("receipt"),
                        snapshot.get("attemptId"),evidence.get("inputHash"),output);
                require(signature(observerKey, json.encode(signed), facts.get("proof")));
                if (rag) return Rag.verify(json.mapper().convertValue(snapshot.get("inputs"),
                        new tools.jackson.core.type.TypeReference<>() {}),rules,facts.get("deployment"),
                        output,facts.get("receipt"),result.assertions());
                if (trajectory) return new Trajectory(rules).verify(output,facts.get("receipt"),result.assertions());
                Metrics.data(output);
                var verified = new TreeMap<String,Boolean>();
                var remaining = new HashMap<>(rules);
                for (var a : result.assertions()) {
                    require(a.get("rule") instanceof String);
                    var id = (String)a.get("rule");
                    var rule = (Map<?,?>) remaining.remove(id);
                    require(rule != null);
                    var field = rule.get("field");
                    var actual = output.get(field);
                    require(actual != null);
                    boolean passed = Metrics.matches(rule,actual);
                    require(a.equals(Map.of("rule",id,"expected",rule,"actual",actual,"passed",passed,
                            "evidenceRef",facts.get("receipt") + "#/output/" + field)));
                    verified.put(id,passed);
                }
                require(remaining.isEmpty());
                return verified;
            }
            require("equals-v1".equals(snapshot.get("rulesVersion")));
            require(facts.keySet().equals(Set.of("deployment","receipt","status")));
        } else {
            var fixture = targets.fixture(key);
            var sample = fixture.cases().get(snapshot.get("caseKey"));
            require("FIXTURE".equals(evidence.get("source")) && fixture.hash().equals(evidence.get("fixtureHash")));
            require(sample != null && sample.facts().stream().allMatch(k -> facts.get(k)!=null));
            rules = sample.rules();
        }
        var remaining = new HashMap<>(rules);
        var verified = new TreeMap<String,Boolean>();
        for (var assertion : result.assertions()) {
            require(assertion.keySet().equals(Set.of("rule","passed","expected","actual")));
            Object expected = remaining.remove(assertion.get("rule"));
            Object actual = assertion.get("actual");
            require(expected!=null && expected.equals(assertion.get("expected")) && actual!=null);
            require(!http || Targets.scalar(actual));
            require(Boolean.valueOf(expected.equals(actual)).equals(assertion.get("passed")));
            verified.put((String) assertion.get("rule"),expected.equals(actual));
        }
        require(remaining.isEmpty());
        return verified;
    }
}
