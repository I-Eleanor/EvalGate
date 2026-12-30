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

    @Nested
    class Imports {
        String root;
        final String row = """
            {"caseKey":"c1","severity":"CRITICAL","input":{"cm":100},"expected":{"m":1,"exact":true}}
            """;

        @BeforeEach
        void httpProject() throws Exception {
            root = "/projects/" + create("/projects", json.encode(Map.of("code","batch-"+UUID.randomUUID(),
                    "name","import","adapterKey","http-v1"))) + "/suites";
        }

        HttpResponse<String> upload(String path, byte[] bytes) throws Exception {
            var req = HttpRequest.newBuilder(URI.create("http://127.0.0.1:"+port+"/api/v1"+path))
                    .header("Content-Type","application/x-ndjson").timeout(Duration.ofSeconds(30))
                    .POST(HttpRequest.BodyPublishers.ofByteArray(bytes)).build();
            return client.send(req,HttpResponse.BodyHandlers.ofString());
        }

        JsonNode preview(String file) throws Exception {
            return expect(200, upload(root+"/preview",file.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
        }

        String publish(String hash) {
            return root+"/import?suiteKey=units&revision=1&datasetHash="+hash;
        }

        String rows(int count) {
            return java.util.stream.IntStream.rangeClosed(1,count)
                    .mapToObj(i -> row.replace("c1","c"+i)).collect(java.util.stream.Collectors.joining());
        }

        @Test
        void trajectoryImport() throws Exception {
            String path = root + "/preview?rulesVersion=trajectory-v1";
            String valid = row.replace("{\"m\":1,\"exact\":true}", """
                    {"goals":{"first":{"tools":["find","read"],"args":{"x":1},"after":[]},
                    "second":{"tools":["store"],"args":{"x":1},"after":["first"]}},
                    "write":"second","values":{"x":1}}
                    """.replace("\n",""));
            var accepted = expect(200,upload(path,valid.getBytes()));
            assertEquals(1,accepted.get("cases").size());
            String url = publish(accepted.get("datasetHash").asString())+"&rulesVersion=trajectory-v1";
            for (String bad : List.of(valid.replace("[]","[\"second\"]"),valid.replace("[]","[\"unknown\"]"),
                    valid.replace("store","read"),valid.replace("find","script"),valid.replace("\"x\"","\"success\""))) {
                var issues = expect(200,upload(path,(valid+bad.replace("c1","c2")).getBytes()));
                assertEquals(2,issues.at("/errors/0/line").asInt());
                expect(422,upload(url,bad.getBytes()));
            }
            assertTrue(get(root).get("items").isEmpty());
            expect(201,upload(url,valid.getBytes()));
            expect(200,upload(url,valid.getBytes()));
            String changed = valid.replace("find","cached");
            var hash = expect(200,upload(path,changed.getBytes())).get("datasetHash").asString();
            expect(409,upload(publish(hash)+"&rulesVersion=trajectory-v1",changed.getBytes()));
            assertEquals(1,get(root).get("items").size());
        }

        @Test
        void metricProtocol() throws Exception {
            String path = root + "/preview?rulesVersion=";
            String valid = row.replace("{\"m\":1,\"exact\":true}",
                    "{\"delta\":{\"op\":\"near-v1\",\"field\":\"m\",\"value\":-2147483648,\"tolerance\":2147483647}}");
            expect(400, upload(path+"metrics-v3",valid.getBytes()));
            assertEquals(1,preview(valid).get("errors").size());
            var accepted = expect(200,upload(path+"metrics-v2",valid.getBytes()));
            assertEquals(1,accepted.get("cases").size());
            for (String bad : List.of(valid.replace("near-v1","near-v3"),valid.replace("near-v1","script"),
                    valid.replace(":2147483647",":2147483648"),valid.replace(":2147483647",":-1"),
                    valid.replace(":2147483647",":true"),valid.replace(":100",":1.0"),
                    valid.replace("delta","passed"),valid.replace("cm","script"),
                    valid.replace(":100",":\"Bearer hidden\""),valid.replace(":100",":\""+"a".repeat(129)+"\""))) {
                assertEquals(1,expect(200,upload(path+"metrics-v2",bad.getBytes())).get("errors").size());
                expect(422,upload(publish(accepted.get("datasetHash").asString())+"&rulesVersion=metrics-v2",bad.getBytes()));
            }
            assertTrue(get(root).get("items").isEmpty());
        }

        @Test
        void strictLinesAndRedaction() throws Exception {
            String bad = row + row + "\n{private-marker\n" + row.replace("100","2147483648")
                    + row.replace("cm","api_key_value") + row.replace("100","false,\"cm\":1")
                    + row.replace("100","\"private-marker\"") + row.replace("100","1.3")
                    + row.replace("100","null") + row.replace("CRITICAL","unknown")
                    + row.replace("cm","url") + row.strip()+row + row.replace("\"c1\"","2")
                    + row.replace("c1","c2").replace("100","[]") + row.replace("c1","c3").replace("m\":1,","token\":1,")
                    + row.replace("c1","c4").replace("100","{}") + row.replace("c1","c5").replace("100","1},\"extra\":{\"x\":1");
            var check = preview(bad);
            assertTrue(check.get("cases").isEmpty());
            assertTrue(check.get("datasetHash").isNull());
            assertFalse(check.toString().contains("private-marker"));
            assertFalse(check.toString().contains("api_key"));
            assertEquals(17,check.get("errors").size(),check.toString());
            for (int i=0;i<17;i++) assertEquals(i+2,check.get("errors").get(i).get("line").asInt());
            assertTrue(check.at("/errors/0/message").asString().contains("第 1 行"));
            assertEquals(check, expect(422,upload(publish("bad"),bad.getBytes())));
            var invalid = (row+"xx\n"+row.replace("c1","ok")).getBytes();
            invalid[row.length()] = (byte)0xff;
            assertEquals(2,expect(200,upload(root+"/preview",invalid)).at("/errors/0/line").asInt());
            System.out.println("IMPORT rejected lines 2..18; malformed UTF-8 line 2; no raw invalid content echoed");
            assertEquals(1,preview("").at("/errors/0/line").asInt());
            expect(400,upload(project+"/suites/preview",row.getBytes()));
            assertTrue(get(root).get("items").isEmpty());
        }

        @Test
        void compatibleSinglePublishAndStrictImport() throws Exception {
            var check = preview(row);
            var hash = check.get("datasetHash").asString();
            String single = """
                {"suiteKey":"units","revision":1,"rulesVersion":"equals-v1","cases":%s}
                """.formatted(check.get("cases"));
            String id = create(root,single);
            assertEquals(id,expect(200,upload(publish(hash),row.getBytes())).get("id").asString());
            expect(409,request(root,single,null));
            create(root,single.replace("units","metrics").replace("cm","tokenCount"));
            assertEquals(1,preview(row.replace("cm","tokenCount")).at("/errors/0/line").asInt());
            assertEquals(1,preview(row.replace("c1","secret-ID")).at("/errors/0/line").asInt());
            expect(400,upload(publish(hash).replace("units","api_key"),row.getBytes()));
            expect(400,upload(publish(hash).replace("revision=1","revision=0"),row.getBytes()));
            var fields = new TreeMap<String,Integer>();
            for (int i=1;i<=32;i++) fields.put("n"+i,i);
            assertEquals(1,preview(row.replace("{\"cm\":100}",json.encode(fields))).get("cases").size());
            fields.put("n33",33);
            assertEquals(1,preview(row.replace("{\"cm\":100}",json.encode(fields))).get("errors").size());
            assertEquals(2,get(root).get("items").size());
        }

        @Test
        void boundsAndSnapshots() throws Exception {
            var max = rows(500);
            var check = preview(max);
            assertEquals(500,check.get("cases").size());
            var hash = check.get("datasetHash").asString();
            assertEquals(501,preview(rows(501)).at("/errors/0/line").asInt());
            expect(422,upload(publish(hash),rows(501).getBytes()));
            assertEquals(413,upload(root+"/preview",new byte[1048577]).statusCode());
            assertEquals(413,upload(publish(hash),new byte[1048577]).statusCode());
            assertEquals(hash,preview(" ".repeat(1048576-max.length())+max).get("datasetHash").asString());
            assertEquals("PREVIEW_CHANGED",expect(409,upload(publish(hash),row.getBytes())).get("code").asString());
            assertTrue(get(root).get("items").isEmpty());
            var id = expect(201,upload(publish(hash),max.getBytes())).get("id").asString();
            var before = get(root);
            assertEquals(500,before.at("/items/0/caseCount").asInt());
            assertEquals(hash,before.at("/items/0/datasetHash").asString());
            var formatted = "\uFEFF"+max.replace("\n","\r\n").replace("\"m\":1,\"exact\":true","\"exact\":true,\"m\":1");
            assertEquals(id,expect(200,upload(publish(hash),formatted.getBytes(java.nio.charset.StandardCharsets.UTF_8))).get("id").asString());
            assertEquals("VERSION_CONFLICT",expect(409,upload(publish(preview(row).get("datasetHash").asString()),
                    row.getBytes())).get("code").asString());
            assertEquals(before,get(root));
            assertEquals("NEVER",get(root+"/"+id+"/cases").at("/items/0/replayPolicy").asString());
            expect(404,request(project+"/suites/"+id+"/cases",null,null));
            System.out.println("IMPORT size 1048576 accepted 1048577 rejected; 500 accepted 501 rejected; replay=200 conflict=409");
            assertEquals(500,sql.queryForObject("SELECT COUNT(*) FROM case_item WHERE suite_version_id=?",Integer.class,id));
        }

        @Test
        void oneWinnerAcrossTwelveConcurrentImports() throws Exception {
            var gate = new java.util.concurrent.CyclicBarrier(12);
            var files = List.of(rows(100),rows(100).replace("CRITICAL","NORMAL"));
            var hashes = List.of(preview(files.get(0)).get("datasetHash").asString(),
                    preview(files.get(1)).get("datasetHash").asString());
            var codes = new TreeMap<Integer,Integer>();
            var ids = new HashSet<String>();
            try (var pool = java.util.concurrent.Executors.newFixedThreadPool(12)) {
                var futures = java.util.stream.IntStream.range(0,12).mapToObj(i -> pool.submit(() -> {
                    gate.await(10,java.util.concurrent.TimeUnit.SECONDS);
                    return upload(publish(hashes.get(i%2)),files.get(i%2).getBytes());
                })).toList();
                for (int i=0;i<12;i++) {
                    var response = futures.get(i).get();
                    int code = response.statusCode();
                    codes.merge(code,1,Integer::sum);
                    if (code == 409) assertEquals("VERSION_CONFLICT",expect(409,response).get("code").asString());
                    else {
                        var result = expect(code == 201 ? 201 : 200,response);
                        assertEquals(code == 201,result.get("created").asBoolean());
                        assertEquals(hashes.get(i%2),result.get("datasetHash").asString());
                        ids.add(result.get("id").asString());
                    }
                }
            }
            assertEquals(Map.of(201,1,200,5,409,6),codes);
            assertEquals(1,ids.size());
            assertEquals(1,get(root).get("items").size());
            assertEquals(100,get(root).at("/items/0/caseCount").asInt());
            System.out.println("IMPORT race "+codes+" versions=1 cases=100");
        }

        @Test
        void rollbackAfter250InsertsAndRetry() throws Exception {
            var data = rows(251).replace(":\"c", ":\"fault-c");
            var path = publish(preview(data).get("datasetHash").asString());
            int count = sql.queryForObject("SELECT COUNT(*) FROM case_item",Integer.class);
            // Test-only uniqueness violation on c251 after the first 250 distinct inserts.
            sql.execute("""
                CREATE UNIQUE INDEX import_fault ON case_item
                (suite_version_id, (CASE WHEN case_key IN ('fault-c250','fault-c251') THEN 1 ELSE NULL END))
                """);
            try {
                assertEquals("ALREADY_EXISTS",expect(409,upload(path,data.getBytes())).get("code").asString());
                assertTrue(get(root).get("items").isEmpty());
                assertEquals(count,sql.queryForObject("SELECT COUNT(*) FROM case_item",Integer.class));
            } finally {
                sql.execute("DROP INDEX import_fault ON case_item");
            }
            expect(201,upload(path,data.getBytes()));
            assertEquals(251,get(root).at("/items/0/caseCount").asInt());
            System.out.println("IMPORT fault at 251 after 250 inserts: versions=0 cases=0 retry=251");
        }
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

    static final String witnessKey = UUID.randomUUID().toString();

    @org.springframework.test.context.DynamicPropertySource
    static void witness(org.springframework.test.context.DynamicPropertyRegistry registry) {
        registry.add("EG_OBSERVER_KEY", () -> witnessKey);
    }

    @Test
    void signedMetricsRejectForgedPass() throws Exception {
        project = "/projects/"+create("/projects",json.encode(Map.of("name","metrics","code","metrics","adapterKey","http-v1")));
        var config = get("/projects/targets").get("observed-stable");
        String v = json.encode(Map.of("label","first","targetRef","observed-stable","configSnapshot",config));
        baseline = create(project+"/versions",v);
        candidate = create(project+"/versions",v.replace("first","second"));
        var spec = Map.of("op","near-v1","field","m","value",Integer.MIN_VALUE,"tolerance",Integer.MAX_VALUE);
        String data = dataset(CASE.replace("\"steps\":[\"a\",\"b\"]","\"cm\":1")
                .replace("{\"count\":2}",json.encode(Map.of("distance",spec))).replace("empty","none"))
                .replace("r1","metrics-v2");
        suite = create(project+"/suites",data);
        long task = expect(202,request(project+"/tasks",body(1),"signed")).get("taskId").asLong();
        long unit = sql.queryForList("SELECT id FROM execution WHERE task_id=?",Long.class,task).getFirst();
        var s = attempts.claim(unit,claim(unit,1,"one"));
        long id = Long.parseLong(s.get("attemptId").toString());
        var e = evidence(s);
        e.put("expectedHash",json.hash(Map.of("distance",spec)));
        e.put("source","HTTP");
        e.put("fixtureHash",json.hash(mapper.convertValue(config,Map.class)));
        var receipt = s.get("isolationId");
        var output = new HashMap<>(Map.of("m",Integer.MAX_VALUE));
        var facts = new HashMap<String,Object>(Map.of("receipt",receipt,"deployment","stable","status",200,"output",output));
        e.put("facts",facts);
        var mac = javax.crypto.Mac.getInstance("HmacSHA256");
        mac.init(new javax.crypto.spec.SecretKeySpec(witnessKey.getBytes(),"HmacSHA256"));
        var signed = json.encode(List.of("metrics-v2","stable",receipt,s.get("attemptId"),e.get("inputHash"),output));
        String proof = HexFormat.of().formatHex(mac.doFinal(signed.getBytes()));
        var metric = new HashMap<String,Object>(Map.of("rule","distance","expected",spec,"actual",Integer.MAX_VALUE,
                "passed",true,"evidenceRef",receipt+"#/output/m"));
        var pass = new AttemptApi.Result(unit,"PASS",List.of(metric),e,1L,null,null);
        var fail = new AttemptApi.Result(unit,"BUSINESS_FAIL",List.of(metric),e,1L,null,null);
        var unverified = new AttemptApi.Result(unit,"EXECUTION_ERROR",List.of(metric),e,1L,"TIMEOUT",null);
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",unverified));
        facts.put("proof",proof);
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
        metric.put("actual",Integer.MIN_VALUE);
        output.put("m",Integer.MIN_VALUE);
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
        output.put("m",Integer.MAX_VALUE);
        metric.put("actual",Integer.MAX_VALUE);
        metric.put("passed",false);
        for (var key : List.of("proof","output","receipt")) {
            var removed = facts.remove(key);
            assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",fail));
            facts.put(key,removed);
        }
        var ref = metric.put("evidenceRef","another#/output/m");
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",fail));
        metric.put("evidenceRef",ref);
        assertEquals(0,sql.queryForObject("SELECT COUNT(*) FROM attempt_result WHERE attempt_id=?",Integer.class,id));
        assertTrue(attempts.report(id,"one",fail));
        assertFalse(attempts.report(id,"one",fail));
    }

    @Test
    void signedTrajectoryRejectsFabricatedWrite() throws Exception {
        project = "/projects/"+create("/projects",json.encode(Map.of("name","trajectory","code","trajectory","adapterKey","http-v1")));
        var config = get("/projects/targets").get("observed-stable");
        String v = json.encode(Map.of("label","first","targetRef","observed-stable","configSnapshot",config));
        baseline = create(project+"/versions",v);
        candidate = create(project+"/versions",v.replace("first","second"));
        var args = Map.of("cm",1);
        var goal = Map.of("tools",List.of("store"),"args",args,"after",List.of());
        var plan = Map.of("goals",Map.of("save",goal),"write","save","values",args);
        String data = dataset(CASE.replace("\"steps\":[\"a\",\"b\"]","\"cm\":1")
                .replace("{\"count\":2}",json.encode(plan)).replace("empty","none"))
                .replace("r1","trajectory-v1");
        expect(400,request(project+"/suites",data.replace("[]","[\"save\"]"),null));
        expect(400,request(project+"/suites",data.replace("store","script"),null));
        suite = create(project+"/suites",data);
        long task = expect(202,request(project+"/tasks",body(1),"signed")).get("taskId").asLong();
        long unit = sql.queryForList("SELECT id FROM execution WHERE task_id=?",Long.class,task).getFirst();
        var s = attempts.claim(unit,claim(unit,1,"one"));
        long id = Long.parseLong(s.get("attemptId").toString());
        var e = evidence(s);
        e.put("expectedHash",json.hash(plan));
        e.put("source","HTTP");
        e.put("fixtureHash",json.hash(mapper.convertValue(config,Map.class)));
        var receipt = s.get("isolationId");
        var output = new HashMap<String,Object>();
        output.put("steps",List.of(Map.of("tool","store","status","OK","args",args)));
        output.put("writes",List.of());
        var facts = new HashMap<String,Object>(Map.of("receipt",receipt,"deployment","stable","status",200,"output",output));
        e.put("facts",facts);
        var mac = javax.crypto.Mac.getInstance("HmacSHA256");
        mac.init(new javax.crypto.spec.SecretKeySpec(witnessKey.getBytes(),"HmacSHA256"));
        var signed = json.encode(List.of("trajectory-v1","stable",receipt,s.get("attemptId"),e.get("inputHash"),output));
        facts.put("proof",HexFormat.of().formatHex(mac.doFinal(signed.getBytes())));
        var checks = new ArrayList<Map<String,Object>>();
        for (String rule : List.of("selection","arguments","dependencies","redundancy","recovery")) {
            var actual = new HashMap<String,Object>();
            actual.put("steps",List.of());
            if (rule.equals("selection")) actual.put("missing",List.of());
            checks.add(Map.of("rule",rule,"actual",actual,"expected",Map.of("violations",0),
                    "passed",true,"evidenceRef",receipt+"#/output/steps"));
        }
        var effect = new HashMap<String,Object>(Map.of("rule","effects","expected",Map.of("write","save","values",args),
                "actual",Map.of("steps",List.of(),"count",1),"passed",true,"evidenceRef",receipt+"#/output/writes"));
        checks.add(effect);
        var pass = new AttemptApi.Result(unit,"PASS",checks,e,1L,null,null);
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
        output.put("writes",List.of(Map.of("step",1,"values",args)));
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
        output.put("writes",List.of());
        checks.removeLast();
        assertThrows(io.evalgate.common.Problem.class, () -> attempts.report(id,"one",pass));
        effect.put("passed",false);
        effect.put("actual",Map.of("steps",List.of(1),"count",0));
        checks.add(effect);
        var fail = new AttemptApi.Result(unit,"BUSINESS_FAIL",checks,e,1L,null,null);
        assertTrue(attempts.report(id,"one",fail));
        assertFalse(attempts.report(id,"one",fail));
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
