package io.evalgate.catalog;

import java.util.Map;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import io.evalgate.catalog.Catalog.*;
import io.evalgate.common.Json;
import io.evalgate.common.Page;
import io.evalgate.common.Page.Window;

@RestController
@RequestMapping("/api/v1/projects")
record CatalogApi(Catalog catalog, CatalogMapper db, Json json, Targets targets) {
    @GetMapping("/targets")
    Map<String,Map<String,Object>> targetsList() { return targets.options(); }

    record Created(String id) {}

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    Created create(@Valid @RequestBody Project project) {
        return new Created(catalog.create(project));
    }

    @PostMapping("/{project}/versions")
    @ResponseStatus(HttpStatus.CREATED)
    Created publish(@PathVariable long project, @Valid @RequestBody Version version) {
        return new Created(catalog.publish(project, version));
    }

    @PostMapping("/{project}/suites")
    @ResponseStatus(HttpStatus.CREATED)
    Created publish(@PathVariable long project, @Valid @RequestBody Suite suite) {
        return new Created(catalog.publish(project, suite));
    }

    @GetMapping
    Page<?> projects(Window w) {
        return w.page(db.projects(w), CatalogApi::id);
    }

    @GetMapping("/{project}/versions")
    Page<?> versions(@PathVariable long project, Window w) {
        catalog.requireProject(project);
        var rows = db.versions(project, w);
        rows.forEach(row -> json.decode(row, "configSnapshot"));
        return w.page(rows, CatalogApi::id);
    }

    @GetMapping("/{project}/suites")
    Page<?> suites(@PathVariable long project, Window w) {
        catalog.requireProject(project);
        return w.page(db.suites(project, w), CatalogApi::id);
    }

    @GetMapping("/{project}/suites/{suite}/cases")
    Page<?> cases(@PathVariable long project, @PathVariable long suite, Window w) {
        if (db.caseIds(project, suite).isEmpty()) throw new io.evalgate.common.Problem(404, "NOT_FOUND", "用例集不存在");
        var rows = db.cases(project, suite, w);
        rows.forEach(row -> json.decode(row, "input", "expected"));
        return w.page(rows, CatalogApi::id);
    }

    private static String id(Map<String,Object> row) {
        return row.get("id").toString();
    }
}
