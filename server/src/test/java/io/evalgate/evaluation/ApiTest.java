package io.evalgate.evaluation;

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.UUID;

import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import io.evalgate.MysqlTest;
import static org.junit.jupiter.api.Assertions.*;

@org.springframework.context.annotation.Import(StubExecutor.class)
class ApiTest extends MysqlTest {
    @Value("${local.server.port}") int port;
    @Autowired ObjectMapper mapper;
    @Autowired JdbcTemplate sql;
    final HttpClient client = HttpClient.newHttpClient();
    String project, baseline, candidate, suite;
    static final String CASE = """
        {"caseKey":"echo","input":{"steps":["a","b"]},"expected":{"count":2},
         "severity":"CRITICAL","fixtureRef":"empty","replayPolicy":"SAFE"}
        """;

    HttpResponse<String> request(String path, String body, String key) throws Exception {
        var builder = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + "/api/v1" + path))
                .timeout(Duration.ofSeconds(20)).header("Content-Type", "application/json");
        if (key != null) builder.header("Idempotency-Key", key);
        if (body != null) builder.POST(HttpRequest.BodyPublishers.ofString(body));
        var response = client.send(builder.build(), HttpResponse.BodyHandlers.ofString());
        assertTrue(response.headers().firstValue("X-Trace-Id").orElseThrow().matches("[a-f0-9]{32}"));
        return response;
    }

    JsonNode expect(int status, HttpResponse<String> response) {
        assertEquals(status, response.statusCode(), response.body());
        return mapper.readTree(response.body());
    }

    JsonNode get(String path) throws Exception {
        return expect(200, request(path, null, null));
    }

    String create(String path, String body) throws Exception {
        var id = expect(201, request(path, body, null)).get("id");
        assertTrue(id.isString());
        return id.asString();
    }

    String newProject() throws Exception {
        return "/projects/" + create("/projects", """
                {"code":"p%s","name":"Echo","adapterKey":"echo"}
                """.formatted(UUID.randomUUID()));
    }

    String version(String path, String label) throws Exception {
        return create(path + "/versions", """
                {"label":"%s","targetRef":"isolated","configSnapshot":{"commit":"%s"}}
                """.formatted(label, label));
    }

    String dataset(String cases) {
        return """
                {"suiteKey":"sample","revision":1,"rulesVersion":"v1","cases":[%s]}
                """.formatted(cases);
    }

    @BeforeEach
    void setup() throws Exception {
        project = newProject();
        baseline = version(project, "a");
        candidate = version(project, "b");
        suite = create(project + "/suites", dataset(CASE));
    }

    @Test
    void catalogPaginationAndSnapshots() throws Exception {
        assertFalse(get("/projects").get("items").isEmpty());
        var page = get(project + "/versions?limit=1");
        assertEquals(baseline, page.get("nextCursor").asString());
        assertEquals("a", page.at("/items/0/configSnapshot/commit").asString());
        assertEquals(candidate, get(project + "/versions?cursor=" + baseline).at("/items/0/id").asString());
        assertEquals(1, get(project + "/suites").at("/items/0/caseCount").asInt());
        assertEquals("b", get(project + "/suites/" + suite + "/cases").at("/items/0/input/steps/1").asString());
        expect(400, request("/projects?limit=101", null, null));
        expect(400, request(project + "/versions", """
            {"label":"c","targetRef":"https://example.org","configSnapshot":{"x":1}}
            """, null));
        expect(400, request(project + "/versions", """
            {"label":"c","targetRef":"ref","configSnapshot":{"nested":[{"access_key":"fake"}]}}
            """, null));
    }

    @Test
    void duplicateScenarioRollsBackSuite() throws Exception {
        String path = newProject() + "/suites";
        expect(400, request(path, dataset(""), null));
        expect(409, request(path, dataset(CASE + "," + CASE), null));
        assertTrue(get(path).get("items").isEmpty());
        create(path, dataset(CASE));
    }

    String body(int repetitions) {
        return """
            {"baselineId":"%s","candidateId":"%s","suiteVersionId":"%s","repetitions":%d}
            """.formatted(baseline, candidate, suite, repetitions);
    }

    @Test
    void concurrentSubmission() throws Exception {
        var gate = new java.util.concurrent.CyclicBarrier(12);
        var ids = new java.util.HashSet<String>();
        int accepted = 0;
        try (var pool = java.util.concurrent.Executors.newFixedThreadPool(12)) {
            var futures = java.util.stream.IntStream.range(0, 12).mapToObj(i -> pool.submit(() -> {
                gate.await(10, java.util.concurrent.TimeUnit.SECONDS);
                return request(project + "/tasks", body(3), "Run");
            })).toList();
            for (var future : futures) {
                var response = future.get();
                if (response.statusCode() == 202) accepted++;
                else expect(200, response);
                var task = mapper.readTree(response.body());
                assertTrue(task.get("taskId").isString());
                ids.add(task.get("taskId").asString());
                assertEquals("/api/v1/tasks/" + task.get("taskId").asString(),
                        response.headers().firstValue("Location").orElseThrow());
                assertEquals(6, task.get("pending").asInt());
                assertTrue(task.get("verdict").isNull());
            }
        }
        assertEquals(1, accepted);
        assertEquals(1, ids.size());
        assertEquals(1, get(project + "/tasks").get("items").size());
        assertEquals(6, sql.queryForObject("SELECT COUNT(DISTINCT isolation_id) FROM execution WHERE task_id=?",
                Integer.class, ids.iterator().next()));
        assertEquals("IDEMPOTENCY_CONFLICT", expect(409, request(project + "/tasks", body(2), "Run")).get("code").asString());
        expect(202, request(project + "/tasks", body(3), "run"));
    }

    @Test
    void invalidPlansAreRejected() throws Exception {
        String path = project + "/tasks";
        expect(400, request(path, body(1), null));
        expect(400, request(path, body(0), "key"));
        expect(400, request(path, body(Integer.MAX_VALUE), "key"));
        String original = candidate;
        candidate = baseline;
        expect(422, request(path, body(1), "key"));
        candidate = version(newProject(), "other");
        expect(422, request(path, body(1), "key"));
        candidate = original;
        suite = create(newProject() + "/suites", dataset(CASE));
        expect(422, request(path, body(1), "key"));
        assertTrue(get(path).get("items").isEmpty());
        expect(404, request("/tasks/999999", null, null));
    }

    @Autowired StubExecutor stub;
    @Autowired Lifecycle lifecycle;

    @Test
    void failureAfterTwoBatchesRollsBackAndAllowsRetry() throws Exception {
        int before = sql.queryForObject("SELECT COUNT(*) FROM execution", Integer.class);
        stub.fail = true;
        try {
            expect(503, request(project + "/tasks", body(126), "retry"));
            assertEquals(252, stub.planned);
        } finally {
            stub.fail = false;
        }
        assertTrue(get(project + "/tasks").get("items").isEmpty());
        assertEquals(before, sql.queryForObject("SELECT COUNT(*) FROM execution", Integer.class));
        expect(202, request(project + "/tasks", body(126), "retry"));
    }

    @Test
    void resultsAndGuardedTransitions() throws Exception {
        var first = expect(202, request(project + "/tasks", body(1), "result"));
        long task = first.get("taskId").asLong();
        String path = "/tasks/" + task;
        expect(409, request(path + "/report", null, null));
        String units = path + "/executions";
        long base = get(units + "?caseKey=echo&role=BASELINE").at("/items/0/executionId").asLong();
        long other = get(units + "?role=CANDIDATE").at("/items/0/executionId").asLong();
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.finish(task));
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.startUnit(base));
        lifecycle.start(task);
        long attempt = stub.report(base, "PASS");
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.startUnit(base));
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.finish(task));
        assertEquals(1, get(path).get("completed").asInt());
        stub.report(other, "BUSINESS_FAIL");
        lifecycle.finish(task);
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.start(task));
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.completeUnit(other, attempt));
        var replay = expect(200, request(project + "/tasks", body(1), "result"));
        assertEquals("FINISHED", replay.get("status").asString());
        assertEquals(first.get("traceId"), replay.get("traceId"));
        assertEquals(2, replay.get("completed").asInt());
        assertEquals(1, replay.get("passed").asInt());
        assertEquals(1, replay.get("businessFailed").asInt());
        assertEquals(1, get(units + "?state=BUSINESS_FAIL").get("items").size());
        var pair = get(path + "/report").at("/pairs/items/0");
        assertEquals("PASS", pair.get("baselineState").asString());
        assertEquals("BUSINESS_FAIL", pair.get("candidateState").asString());
        var attempts = get("/executions/" + other + "/attempts").get("items");
        assertEquals(2, attempts.size());
        assertEquals("EXPIRED", attempts.at("/0/status").asString());
        assertEquals("stub", attempts.at("/1/evidence/source").asString());
        assertEquals(2, attempts.at("/1/expected/count").asInt());
        assertEquals(1, attempts.at("/1/assertions/0/actual").asInt());
        assertTrue(attempts.at("/1/cost").isNull());
    }

    @Test
    void wrongAttemptCannotFinishRunningUnit() throws Exception {
        long task = expect(202, request(project + "/tasks", body(1), "ownership")).get("taskId").asLong();
        var units = get("/tasks/" + task + "/executions").get("items");
        long a = units.at("/0/executionId").asLong();
        long b = units.at("/1/executionId").asLong();
        lifecycle.start(task);
        long attempt = stub.report(a, "EXECUTION_ERROR");
        lifecycle.startUnit(b);
        assertThrows(io.evalgate.common.Problem.class, () -> lifecycle.completeUnit(b, attempt));
        assertThrows(org.springframework.dao.DataIntegrityViolationException.class,
                () -> sql.update("UPDATE execution SET final_attempt_id=? WHERE id=?", attempt, b));
        var summary = get("/tasks/" + task);
        assertEquals(1, summary.get("executionErrors").asInt());
        assertEquals(1, summary.get("running").asInt());
    }

    @Test
    void idempotencyScopeAndNormalizedBody() throws Exception {
        String key = "replay";
        var first = expect(202, request(project + "/tasks", body(1), key));
        String reordered = """
            {"repetitions":1,"suiteVersionId":"%s","candidateId":"%s","baselineId":"%s"}
            """.formatted(suite, candidate, baseline);
        var replay = expect(200, request(project + "/tasks", reordered, key));
        assertEquals(first.get("taskId"), replay.get("taskId"));
        setup();
        var independent = expect(202, request(project + "/tasks", body(1), key));
        assertNotEquals(first.get("taskId"), independent.get("taskId"));
    }
}
