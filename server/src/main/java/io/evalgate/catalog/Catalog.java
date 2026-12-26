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

    Catalog(CatalogMapper db, Json json) {
        this.db = db;
        this.json = json;
    }

    public void requireProject(long id) {
        Problem.require(db.project(id));
    }

    @Transactional
    public String create(Project project) {
        db.insertProject(project);
        return db.lastId();
    }

    @Transactional
    public String publish(long project, Version version) {
        requireProject(project);
        String config = json.snapshot(version.configSnapshot());
        db.insertVersion(project, version, config, json.hash(List.of(version.targetRef(), version.configSnapshot())));
        return db.lastId();
    }

    @Transactional
    public String publish(long project, Suite suite) {
        requireProject(project);
        db.insertSuite(project, suite, json.hash(suite.cases()));
        String id = db.lastId();
        for (Scenario scenario : suite.cases()) {
            db.insertCase(id, scenario, json.snapshot(scenario.input()), json.snapshot(scenario.expected()));
        }
        return id;
    }

    public List<Long> plan(long project, long baseline, long candidate, long suite) {
        requireProject(project);
        if (baseline == candidate || db.versionsInProject(project, baseline, candidate) != 2)
            throw new Problem(422, "INVALID_VERSION_PAIR", "请选择该项目的两个不同版本");
        List<Long> cases = db.caseIds(project, suite);
        if (cases.isEmpty()) throw new Problem(422, "INVALID_SUITE", "请选择该项目的非空用例集");
        return cases;
    }
}
