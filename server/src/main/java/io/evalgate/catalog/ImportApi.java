package io.evalgate.catalog;

import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import io.evalgate.common.Json;
import io.evalgate.common.Problem;

@RestController
@RequestMapping("/api/v1/projects/{project}/suites")
record ImportApi(Catalog catalog, CatalogMapper db, JsonLines lines) {
    record Publication(String id, String datasetHash, boolean created) {}

    @PostMapping(value="/preview", consumes="application/x-ndjson")
    JsonLines.Preview preview(@PathVariable long project, @RequestBody(required=false) byte[] file) {
        if (!Targets.HTTP.equals(Problem.require(db.adapter(project)))) throw Problem.invalid();
        return lines.parse(file);
    }

    @PostMapping(value="/import", consumes="application/x-ndjson")
    ResponseEntity<?> publish(@PathVariable long project, @RequestParam String suiteKey, @RequestParam int revision,
                              @RequestParam String datasetHash, @RequestBody(required=false) byte[] file) {
        if (!suiteKey.matches(Catalog.KEY) || Json.sensitive(suiteKey) || revision < 1) throw Problem.invalid();
        var checked = preview(project, file);
        if (!checked.errors().isEmpty()) return ResponseEntity.unprocessableContent().body(checked);
        if (!datasetHash.equals(checked.datasetHash()))
            throw new Problem(409, "PREVIEW_CHANGED", "文件与预览不一致，请重新预览");
        var suite = new Catalog.Suite(suiteKey, revision, "equals-v1", checked.cases());
        var winner = db.published(project, suiteKey, revision);
        if (winner == null) {
            try {
                String id = catalog.publish(project, suite);
                return ResponseEntity.status(201).body(new Publication(id, datasetHash, true));
            } catch (DuplicateKeyException race) {
                // Catalog's transaction has rolled back. Read the committed winner in a new snapshot.
                winner = db.published(project, suiteKey, revision);
                if (winner == null) throw race;
            }
        }
        if (!winner.rules().equals(suite.rulesVersion()) || !winner.hash().equals(datasetHash))
            throw new Problem(409, "VERSION_CONFLICT", "该修订号已有其他内容，请使用新修订号");
        return ResponseEntity.ok(new Publication(winner.id(), datasetHash, false));
    }
}
