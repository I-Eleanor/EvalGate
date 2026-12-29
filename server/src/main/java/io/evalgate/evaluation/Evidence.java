package io.evalgate.evaluation;

import io.evalgate.catalog.Targets;
import io.evalgate.common.Json;
import io.evalgate.common.Problem;
import java.util.*;

final class Evidence {
    private static void require(boolean valid) {
        if (!valid) throw Problem.invalid();
    }

    static Map<String,Boolean> verify(Json json, Targets targets, Map<String,Object> snapshot, AttemptApi.Result result) {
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
            require(facts.keySet().equals(Set.of("deployment","receipt","status")));
            require(config.get("deployment").equals(facts.get("deployment")) && Integer.valueOf(200).equals(facts.get("status")));
            require(snapshot.get("isolationId").equals(facts.get("receipt")));
            rules = json.mapper().convertValue(snapshot.get("expected"),new tools.jackson.core.type.TypeReference<>() {});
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
