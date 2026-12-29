package io.evalgate.catalog;

import java.util.List;
import java.util.Map;

import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import io.evalgate.common.Json;
import io.evalgate.common.Problem;

@Service
public class Catalog {
    static final String KEY = "[A-Za-z0-9][A-Za-z0-9._-]{0,63}";

    public record Project(@NotNull @Pattern(regexp = KEY) String code,
                          @NotBlank @Size(max = 120) String name,
                          @NotNull @Pattern(regexp = KEY) String adapterKey) {}
    public record Version(@NotBlank @Size(max = 64) String label,
                          @NotNull @Pattern(regexp = KEY) String targetRef,
                          @NotEmpty Map<String,Object> configSnapshot) {}
    public record Suite(@NotNull @Pattern(regexp = KEY) String suiteKey, @Positive int revision,
                        @NotNull @Pattern(regexp = KEY) String rulesVersion,
                        @NotEmpty @Size(max = 500) List<@NotNull @Valid Scenario> cases) {}
    public record Scenario(@NotNull @Pattern(regexp = KEY) String caseKey,
                           @NotNull Map<String,Object> input, @NotNull Map<String,Object> expected,
                           @NotNull @Pattern(regexp = "CRITICAL|NORMAL") String severity,
                           @NotNull @Pattern(regexp = KEY) String fixtureRef,
                           @NotNull @Pattern(regexp = "SAFE|NEVER") String replayPolicy) {}

    private final CatalogMapper db;
    private final Json json;
    private final Targets targets;

    Catalog(CatalogMapper db, Json json, Targets targets) {
        this.targets = targets;
        this.db = db;
        this.json = json;
    }

    public void requireProject(long id) {
        Problem.require(db.project(id));
    }

    @Transactional
    public String create(Project project) {
        if (!Targets.HTTP.equals(project.adapterKey())) targets.fixture(project.adapterKey());
        db.insertProject(project);
        return db.lastId();
    }

    @Transactional
    public String publish(long project, Version version) {
        requireProject(project);
        var key = db.adapter(project);
        var config = targets.freeze(key,version);
        db.insertVersion(project, version, json.snapshot(config), json.hash(List.of(key,version.targetRef(),config)));
        return db.lastId();
    }

    @Transactional
    public String publish(long project, Suite suite) {
        requireProject(project);
        String key = db.adapter(project);
        var cases = Targets.HTTP.equals(key) ? suite.cases().stream()
                .map(c -> new Scenario(c.caseKey(),c.input(),c.expected(),c.severity(),c.fixtureRef(),"NEVER"))
                .toList() : suite.cases();
        db.insertSuite(project, suite, json.hash(cases));
        String id = db.lastId();
        for (Scenario scenario : cases) {
            targets.validate(key,suite.rulesVersion(),scenario);
            db.insertCase(id, scenario, json.snapshot(scenario.input()), json.snapshot(scenario.expected()));
        }
        return id;
    }

    public record Plan(List<Long> cases, String scope) {}

    public Plan plan(long project, long baseline, long candidate, long suite) {
        requireProject(project);
        if (baseline == candidate || db.versionsInProject(project, baseline, candidate) != 2)
            throw new Problem(422, "INVALID_VERSION_PAIR", "请选择该项目的两个不同版本");
        List<Long> cases = db.caseIds(project, suite);
        if (cases.isEmpty()) throw new Problem(422, "INVALID_SUITE", "请选择该项目的非空用例集");
        var key = db.adapter(project);
        var base = db.frozen(baseline);
        var next = db.frozen(candidate);
        for (var v : List.of(base,next)) {
            Map<String,Object> config = json.mapper().readValue(v.config(),new tools.jackson.core.type.TypeReference<>() {});
            if (!v.fingerprint().equals(json.hash(List.of(key,v.targetRef(),config)))) throw Problem.invalid();
            if (Targets.HTTP.equals(key)) {
                if (!config.equals(targets.options().get(v.targetRef()))) throw Problem.invalid();
            } else if (!targets.fixture(key).hash().equals(config.get("fixtureHash"))) throw Problem.invalid();
        }
        return new Plan(cases,targets.comparisonScope(base.targetRef(),next.targetRef()));
    }
}
