package io.evalgate.evaluation;

import java.net.URI;
import java.util.Map;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import io.evalgate.catalog.Catalog;
import io.evalgate.common.Json;
import io.evalgate.common.Page;
import io.evalgate.common.Page.Window;
import io.evalgate.common.Problem;

@RestController
@RequestMapping("/api/v1")
record TaskApi(TaskService tasks, Queries queries, Catalog catalog, Json json) {
    @PostMapping("/projects/{project}/tasks")
    ResponseEntity<?> submit(@PathVariable long project, @RequestHeader("Idempotency-Key") String key,
                             @RequestAttribute("X-Trace-Id") String trace,
                             @Valid @RequestBody TaskService.Request request) {
        var result = tasks.submit(project, key, request, trace);
        return ResponseEntity.status(result.created() ? 202 : 200)
                .location(URI.create("/api/v1/tasks/" + result.taskId())).body(summary(result.taskId()));
    }

    @GetMapping("/projects/{project}/tasks")
    Page<?> history(@PathVariable long project, Window w) {
        catalog.requireProject(project);
        var tasks = queries.history(project, w);
        tasks.forEach(row -> json.decode(row, "reasons"));
        return w.page(tasks, row -> row.get("taskId").toString());
    }

    @GetMapping("/tasks/{id}")
    Map<String,Object> summary(@PathVariable long id) {
        var task = Problem.require(queries.summary(id));
        json.decode(task, "reasons");
        return task;
    }

    record Report(Map<String,Object> task, Page<?> pairs) {}

    @GetMapping("/tasks/{id}/report")
    Report report(@PathVariable long id, Window w) {
        var task = summary(id);
        if (!"FINISHED".equals(task.get("status")) && !"TIMED_OUT".equals(task.get("status")))
            throw new Problem(409, "REPORT_NOT_READY", "任务尚未结束");
        var pairs = queries.pairs(id, w);
        pairs.forEach(row -> {
            json.decode(row, "gate");
            if ("STUDY_REPLAY".equals(task.get("gateScope"))) {
                json.decode(row,"baselineStudy","candidateStudy");
            } else {
                row.remove("baselineStudy");
                row.remove("candidateStudy");
            }
            Object protocol = row.remove("reportProtocol");
            if (io.evalgate.catalog.Rag.VERSION.equals(protocol)) {
                json.decode(row,"ragPlan","baselineRank","candidateRank");
            } else {
                row.remove("ragPlan");
                row.remove("baselineRank");
                row.remove("candidateRank");
            }
            if (io.evalgate.catalog.Trajectory.VERSION.equals(protocol)) {
                json.decode(row,"baselineMetrics","candidateMetrics");
                row.put("trajectory",true);
            } else {
                row.remove("baselineMetrics");
                row.remove("candidateMetrics");
            }
        });
        return new Report(task, w.page(pairs, row -> row.get("baselineExecutionId").toString()));
    }

    enum Role { BASELINE, CANDIDATE }
    enum State { PENDING, RUNNING, RETRY_WAIT, PASS, BUSINESS_FAIL, EXECUTION_ERROR, MISSING }

    @GetMapping("/tasks/{id}/executions")
    Page<?> executions(@PathVariable long id, Window w, @RequestParam(required = false) Role role,
                       @RequestParam(required = false) State state, @RequestParam(required = false) String caseKey) {
        summary(id);
        var rows = queries.executions(id, w, role == null ? null : role.name(),
                state == null ? null : state.name(), caseKey);
        return w.page(rows, row -> row.get("executionId").toString());
    }

    @GetMapping("/executions/{id}/attempts")
    Page<?> attempts(@PathVariable long id, Window w) {
        Problem.require(queries.execution(id));
        var rows = queries.attempts(id, w);
        rows.forEach(row -> json.decode(row, "archive", "expected", "assertions", "evidence", "timings"));
        return w.page(rows, row -> row.get("attemptId").toString());
    }
}
