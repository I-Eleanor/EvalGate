package io.evalgate.evaluation;

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;

import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import io.evalgate.MysqlTest;
import static org.junit.jupiter.api.Assertions.*;

@org.springframework.context.annotation.Import(StubExecutor.class)
@org.springframework.test.context.TestPropertySource(properties={
        "evalgate.fixtures=test-fixtures.json", "evalgate.targets=../deploy/http-targets.json"})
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
                {"label":"%s","targetRef":"fixture","configSnapshot":{"commit":"fixture-v1","label":"%s"}}
                """.formatted(label, label));
    }

    String dataset(String cases) {
        return """
                {"suiteKey":"sample","revision":1,"rulesVersion":"r1","cases":[%s]}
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
        assertEquals("a", page.at("/items/0/configSnapshot/label").asString());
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

    @Autowired Attempts attempts;
    @Autowired io.evalgate.common.Json json;

    Map<String,Object> evidence(Map<String,Object> s) {
        var e = new HashMap<>(s);
        e.keySet().retainAll(Set.of("adapterKey","caseKey","version","fixtureRef","rulesVersion","targetRef",
                "traceId","taskId","attemptId","fingerprint","isolationId"));
        e.put("inputHash",json.hash(s.get("inputs")));
        e.put("expectedHash",json.hash(s.get("expected")));
        return e;
    }

    @Test
    void controlledHttp() throws Exception {
        project = "/projects/"+create("/projects",json.encode(Map.of("name","test","code","http","adapterKey","http-v1")));
        var targets = get("/projects/targets");
        String path = project+"/versions";
        String v = json.encode(Map.of("label","first","targetRef","stable","configSnapshot",targets.get("stable")));
        baseline = create(path,v);
        expect(400,request(path,v.replace("stable","unknown"),null));
        expect(400,request(path,v.replace("stable","other"),null));
        candidate = create(path,v.replace("first","renamed"));
        var versions = get(path);
        assertEquals(versions.at("/items/0/fingerprint"),versions.at("/items/1/fingerprint"));
        String data = dataset(CASE.replace("\"steps\":[\"a\",\"b\"]","\"num\":1")
                .replace("empty","none")).replace("r1","equals-v1");
        for (String invalid : List.of(data.replace("num","script"),data.replace("num","api_key"),
                data.replace("num","url"),data.replace("num","authorization"),data.replace("count","password")))
            expect(400, request(project+"/suites",invalid,null));
        expect(400,request(project+"/suites",data.replace("\"num\":1","\"num\":1," +
                String.join(",",java.util.stream.IntStream.range(0,32).mapToObj(i -> "\"n"+i+"\":1").toList())),null));
        expect(413,request(project+"/suites"," ".repeat(1048577),null));
        suite = create(project+"/suites",data);
        assertEquals("NEVER",get(project+"/suites/"+suite+"/cases").at("/items/0/replayPolicy").asString());
        long task = expect(202,request(project+"/tasks",body(2),"http")).get("taskId").asLong();
        var units = sql.queryForList("SELECT id FROM execution WHERE task_id=?",Long.class,task);
        long unit = units.getFirst();
        var s = attempts.claim(unit,claim(unit,1,"one"));
        assertEquals("NEVER",s.get("replayPolicy"));
        long id = Long.parseLong(s.get("attemptId").toString());
        var evidence = evidence(s);
        evidence.put("source","HTTP");
        evidence.put("fixtureHash",json.hash(mapper.convertValue(s.get("configSnapshot"),Map.class)));
        evidence.put("facts",Map.of("receipt",s.get("isolationId"),"deployment","stable","status",200));
        var rule = new HashMap<String,Object>(Map.of("rule","count","expected",2,"actual",2,"passed",true));
        var pass = new AttemptApi.Result(unit,"PASS",List.of(rule),evidence,1L,null,null);
        for (var key : List.of("source","attemptId","facts","fingerprint","traceId","expectedHash")) {
            var value = evidence.remove(key);
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
            evidence.put(key,value);
        }
        for (var key : List.of("rule","actual","expected","passed")) {
            var value = rule.put(key,"invalid");
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
            rule.put(key,value);
        }
        assertTrue(attempts.report(id,"one",pass));
        assertFalse(attempts.report(id,"one",pass));
        for (var other : units.subList(1,4)) {
            attempts.claim(other,claim(other,1,"one"));
            sql.update("UPDATE attempt SET lease_until=UTC_TIMESTAMP(3) WHERE execution_id=?",other);
        }
        attempts.reconcile();
        assertEquals(3,get("/tasks/"+task).get("missing").asInt());
    }

    AttemptApi.Claim claim(long unit, int generation, String worker) {
        long message = sql.queryForObject("SELECT id FROM outbox_event WHERE execution_id=? AND generation=?",
                Long.class,unit,generation);
        return new AttemptApi.Claim(message,generation,UUID.randomUUID(),worker);
    }

    @Test
    void duplicateDeliveryLateResultAndLostResponse() throws Exception {
        long task = expect(202, request(project + "/tasks",body(1),"race")).get("taskId").asLong();
        var units = sql.queryForList("SELECT id FROM execution WHERE task_id=?",Long.class,task);
        long unit = units.getFirst();
        var claims = java.util.List.of(claim(unit,1,"one"),claim(unit,1,"two"));
        var gate = new java.util.concurrent.CyclicBarrier(2);
        try (var pool = java.util.concurrent.Executors.newFixedThreadPool(2)) {
            var jobs = claims.stream().map(c -> pool.submit(() -> {
                gate.await(5,java.util.concurrent.TimeUnit.SECONDS);
                return attempts.claim(unit,c);
            })).toList();
            var first = jobs.getFirst().get();
            var second = jobs.getLast().get();
            boolean won = first.get("status").equals("CLAIMED");
            assertEquals("BUSY",(won ? second : first).get("status"));
            var winner = won ? claims.getFirst() : claims.getLast();
            var original = attempts.claim(unit,winner);
            assertEquals((won ? first : second).get("attemptId"),original.get("attemptId"));
            long old = Long.parseLong(original.get("attemptId").toString());
            assertEquals("RUNNING",attempts.inspect(old,winner.workerId(),true).get("status"));
            sql.update("UPDATE attempt SET lease_until=UTC_TIMESTAMP(3) WHERE id=?",old);
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.inspect(old,winner.workerId(),true));
            attempts.reconcile();
            assertEquals("SKIP",attempts.claim(unit,winner).get("status"));
            var snapshot = attempts.claim(unit,claim(unit,2,"two"));
            long next = Long.parseLong(snapshot.get("attemptId").toString());
            var incomplete = new AttemptApi.Result(unit,"PASS",java.util.List.of(java.util.Map.of("passed",true)),
                    java.util.Map.of(),4L,null,null);
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(next,"two",incomplete));
            var evidence = evidence(snapshot);
            evidence.put("source","FIXTURE");
            evidence.put("facts",Map.of("count",2));
            evidence.put("fixtureHash",json.hash(Map.of()));
            var pass = new AttemptApi.Result(unit,"PASS",List.of(Map.of("rule","count","expected",2,
                    "actual",2,"passed",true)),evidence,4L,null,null);
            var conflict = new AttemptApi.Result(unit,"EXECUTION_ERROR",java.util.List.of(),
                    java.util.Map.of(),2L,"TIMEOUT",null);
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(next,"one",pass));
            assertTrue(attempts.report(next,"two",pass));
            assertFalse(attempts.report(next,"two",pass));
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(next,"two",conflict));
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(old,winner.workerId(),conflict));
            assertEquals(next,sql.queryForObject("SELECT final_attempt_id FROM execution WHERE id=?",Long.class,unit));
            sql.update("UPDATE eval_task SET deadline_at=UTC_TIMESTAMP(3) WHERE id=?",task);
            attempts.reconcile();
            var summary = get("/tasks/"+task);
            assertEquals("TIMED_OUT",summary.get("status").asString());
            assertEquals(1,summary.get("missing").asInt());
            assertEquals(1,summary.get("passed").asInt());
            assertEquals("REVIEW",summary.get("verdict").asString());
            var report = get("/tasks/"+task+"/report");
            assertFalse(attempts.report(next,"two",pass));
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(old,winner.workerId(),conflict));
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(next,"two",conflict));
            attempts.reconcile();
            assertEquals(report,get("/tasks/"+task+"/report"));
        }
    }

    @Test
    void concurrentGateUsesOnlyFinalVerifiedRules() throws Exception {
        long task = expect(202,request(project+"/tasks",body(2),"mixed")).get("taskId").asLong();
        String path = "/tasks/"+task;
        var units = sql.queryForList("SELECT id FROM execution WHERE task_id=? ORDER BY repeat_no,role",Long.class,task);
        for (long unit : units) {
            var snap = attempts.claim(unit,claim(unit,1,"one"));
            var id = Long.parseLong(snap.get("attemptId").toString());
            if (unit == units.getLast()) {
                var error = new AttemptApi.Result(unit,"EXECUTION_ERROR",List.of(),Map.of(),2L,"TIMEOUT",null);
                attempts.report(id,"one",error);
                var retry = attempts.claim(unit,claim(unit,2,"one"));
                attempts.report(Long.parseLong(retry.get("attemptId").toString()),"one",error);
                continue;
            }
            var ev = evidence(snap);
            boolean ok = unit != units.get(1);
            ev.put("source","FIXTURE");
            ev.put("facts",Map.of("count",ok ? 2 : 1));
            ev.put("fixtureHash",json.hash(Map.of()));
            attempts.report(id,"one",new AttemptApi.Result(unit,ok ? "PASS" : "BUSINESS_FAIL",
                    List.of(Map.of("rule","count","expected",2,"actual",ok ? 2 : 1,"passed",ok)),ev,1L,null,null));
        }
        assertTrue(get(path).get("verdict").isNull());
        expect(409,request(path+"/report",null,null));
        try (var pool = java.util.concurrent.Executors.newFixedThreadPool(2)) {
            var job = pool.submit(attempts::reconcile);
            attempts.reconcile();
            job.get();
        }
        var report = get(path+"/report?limit=1");
        assertEquals("BLOCK",report.at("/task/verdict").asString());
        assertEquals(mapper.readTree("[\"NEW_CRITICAL_FAILURE\",\"TIMEOUT\"]"),report.at("/task/reasons"));
        assertEquals("count",report.at("/pairs/items/0/gate/regressed/0").asString());
        var second = get(path+"/report?cursor="+report.at("/pairs/nextCursor").asString());
        assertEquals("INCOMPARABLE",second.at("/pairs/items/0/gate/change").asString());
        assertEquals(get(path+"/executions").at("/items/3/finalAttemptId"),
                second.at("/pairs/items/0/gate/candidateAttemptId"));
        assertEquals(report.get("task"),get(project+"/tasks").at("/items/0"));
    }

    @Test
    void neverReplayUnknownSideEffects() throws Exception {
        suite = create(project+"/suites",dataset(CASE.replace("SAFE","NEVER")).replace("sample","unsafe"));
        long task = expect(202,request(project+"/tasks",body(1),"unsafe")).get("taskId").asLong();
        var units = sql.queryForList("SELECT id FROM execution WHERE task_id=?",Long.class,task);
        for (long unit : units) {
            attempts.claim(unit,claim(unit,1,"one"));
            sql.update("UPDATE attempt SET lease_until=UTC_TIMESTAMP(3) WHERE execution_id=?",unit);
        }
        attempts.reconcile();
        assertEquals(2,get("/tasks/"+task).get("missing").asInt());
        assertEquals(2,sql.queryForObject("SELECT SUM(generation) FROM execution WHERE task_id=?",Integer.class,task));
    }

    @Autowired StubExecutor stub;
    @Autowired Lifecycle lifecycle;

    @Test
    void failureAfterTwoBatchesRollsBackAndAllowsRetry() throws Exception {
        int before = sql.queryForObject("SELECT COUNT(*) FROM execution", Integer.class);
        int events = sql.queryForObject("SELECT COUNT(*) FROM outbox_event",Integer.class);
        stub.fail = true;
        try {
            expect(503, request(project + "/tasks", body(126), "retry"));
            assertEquals(252, stub.planned);
        } finally {
            stub.fail = false;
        }
        assertTrue(get(project + "/tasks").get("items").isEmpty());
        assertEquals(before, sql.queryForObject("SELECT COUNT(*) FROM execution", Integer.class));
        assertEquals(events,sql.queryForObject("SELECT COUNT(*) FROM outbox_event",Integer.class));
        expect(202, request(project + "/tasks", body(126), "retry"));
        assertEquals(events+252,sql.queryForObject("SELECT COUNT(*) FROM outbox_event",Integer.class));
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
        // Stub deliberately bypasses Evidence.verify. Its apparent regression cannot justify a BLOCK.
        assertEquals("REVIEW", replay.get("verdict").asString());
        assertEquals("INSUFFICIENT_EVIDENCE", replay.at("/reasons/0").asString());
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
    void legacyTaskCompletingAfterUpgradeRemainsUnscored() throws Exception {
        long task = expect(202,request(project+"/tasks",body(1),"legacy")).get("taskId").asLong();
        sql.update("UPDATE eval_task SET gate_policy='v1',gate_scope=NULL WHERE id=?",task);
        lifecycle.start(task);
        for (long id : sql.queryForList("SELECT id FROM execution WHERE task_id=?",Long.class,task))
            stub.report(id,"PASS");
        attempts.reconcile();
        var report = get("/tasks/"+task+"/report");
        assertEquals("FINISHED",report.at("/task/status").asString());
        for (var pointer : List.of("/task/verdict","/task/reasons","/task/gateScope","/pairs/items/0/gate"))
            assertTrue(report.at(pointer).isNull(),pointer);
        attempts.reconcile();
        assertEquals(report,get("/tasks/"+task+"/report"));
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
