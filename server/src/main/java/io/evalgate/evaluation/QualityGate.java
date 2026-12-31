package io.evalgate.evaluation;

import io.evalgate.common.Json;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/** One terminal transition per task. Reads only immutable final results, never live target configuration. */
@Service
record QualityGate(JdbcTemplate db, Json json, TransactionTemplate tx) {
    record Side(long id, String state, String attempt, String error, Map<String,Boolean> rules) {
        void check(Set<String> reasons) {
            switch (state) {
                case "MISSING" -> reasons.add("MISSING");
                case "EXECUTION_ERROR" -> reasons.add(switch (error == null ? "" : error) {
                    case "TIMEOUT" -> "TIMEOUT";
                    case "INSUFFICIENT_EVIDENCE" -> "INSUFFICIENT_EVIDENCE";
                    default -> "EXECUTION_ERROR";
                });
                case "PASS", "BUSINESS_FAIL" -> {
                    boolean allPassed = !rules.containsValue(false);
                    if (attempt == null || rules.isEmpty() || rules.values().stream().anyMatch(Objects::isNull)
                            || "PASS".equals(state) != allPassed)
                        reasons.add("INSUFFICIENT_EVIDENCE");
                }
                default -> reasons.add("INSUFFICIENT_EVIDENCE");
            }
        }
    }

    record Detail(String change, Set<String> reasons, String baselineAttemptId, String candidateAttemptId,
                  String baselineError, String candidateError,
                  List<String> regressed, List<String> recovered, List<String> persistent) {}

    static Detail compare(Side base, Side next, boolean critical, String scope) {
        var reasons = new LinkedHashSet<String>();
        base.check(reasons);
        next.check(reasons);
        if (!"STUDY_REPLAY".equals(scope) && !"HTTP_DEPLOYMENT".equals(scope) && !"FIXTURE_LABEL".equals(scope))
            reasons.add("ENVIRONMENT_MISMATCH");
        var regressed = new ArrayList<String>();
        var recovered = new ArrayList<String>();
        var persistent = new ArrayList<String>();
        String change = "INCOMPARABLE";
        if (reasons.isEmpty() && !base.rules.keySet().equals(next.rules.keySet()))
            reasons.add("INSUFFICIENT_EVIDENCE");
        if (reasons.isEmpty()) {
            for (String rule : new TreeSet<>(base.rules.keySet())) {
                boolean before = base.rules.get(rule);
                boolean after = next.rules.get(rule);
                if (before && !after) regressed.add(rule);
                if (!before && after) recovered.add(rule);
                if (!before && !after) persistent.add(rule);
            }
            change = !regressed.isEmpty() ? "REGRESSED" : !recovered.isEmpty() ? "IMPROVED" : "UNCHANGED";
            if (critical && !regressed.isEmpty()) reasons.add("NEW_CRITICAL_FAILURE");
            if (critical && !persistent.isEmpty()) reasons.add("PERSISTING_CRITICAL_FAILURE");
        }
        if ("STUDY_REPLAY".equals(scope)) reasons.add("ARCHIVE_REPLAY");
        return new Detail(change,reasons,base.attempt,next.attempt,base.error,next.error,regressed,recovered,persistent);
    }

    void finishReady() {
        var ready = db.queryForList("""
            SELECT id FROM eval_task t WHERE status IN ('QUEUED','RUNNING')
              AND total=(SELECT COUNT(*) FROM execution WHERE task_id=t.id
                         AND state IN ('PASS','BUSINESS_FAIL','EXECUTION_ERROR','MISSING'))
            """,Long.class);
        for (long task : ready) {
            long start = System.nanoTime();
            if (finish(task) == 1)
                org.slf4j.LoggerFactory.getLogger(QualityGate.class).info("finalized taskId={} durationMs={}",
                        task, (System.nanoTime()-start)/1_000_000);
        }
    }

    int finish(long task) {
        return tx.execute(status -> {
            var rows = db.queryForList("""
                SELECT total,gate_policy,gate_scope FROM eval_task
                WHERE id=? AND status IN ('QUEUED','RUNNING') FOR UPDATE
                """,task);
            if (rows.isEmpty()) return 0;
            var row = rows.getFirst();
            var total = (int) row.get("total");
            var counts = db.queryForMap("""
                SELECT COUNT(*) completed, COUNT(IF(state='MISSING',1,NULL)) missing
                FROM execution WHERE task_id=? AND state IN ('PASS','BUSINESS_FAIL','EXECUTION_ERROR','MISSING')
                """,task);
            if (((Number)counts.get("completed")).intValue() != total) return 0;
            boolean missing = ((Number)counts.get("missing")).intValue() > 0;
            String terminal = missing ? "TIMED_OUT" : "FINISHED";
            if ("v1".equals(row.get("gate_policy")))
                return db.update("UPDATE eval_task SET status=? WHERE id=?",terminal,task);
            if (!"gate-v2".equals(row.get("gate_policy"))) throw new IllegalStateException("Unknown gate policy");
            var reasons = evaluate(task,total,(String)row.get("gate_scope"));
            if (missing) reasons.add("MISSING");
            String verdict = reasons.contains("NEW_CRITICAL_FAILURE") ? "BLOCK"
                    : reasons.isEmpty() ? "PASS" : "REVIEW";
            if (reasons.isEmpty()) reasons.add("CRITICAL_PASSED");
            return db.update("UPDATE eval_task SET status=?,verdict=?,reasons=? WHERE id=?",
                    terminal,verdict,json.encode(reasons),task);
        });
    }

    private Side side(ResultSet rs, String prefix) throws SQLException {
        String rules = rs.getString(prefix+"Rules");
        return new Side(rs.getLong(prefix+"Id"),rs.getString(prefix+"State"),rs.getString(prefix+"Attempt"),
                rs.getString(prefix+"Error"), rules == null ? Collections.emptyMap() :
                json.mapper().readValue(rules,new tools.jackson.core.type.TypeReference<>() {}));
    }

    private Set<String> evaluate(long task, int total, String scope) {
        var reasons = new LinkedHashSet<String>();
        var updates = db.query("""
            SELECT b.id bId,b.state bState,b.final_attempt_id bAttempt,ba.error_code bError,br.verified_rules bRules,
                   d.id dId,d.state dState,d.final_attempt_id dAttempt,da.error_code dError,dr.verified_rules dRules,
                   s.rules_version,c.severity
            FROM execution b JOIN execution d ON d.task_id=b.task_id AND d.case_item_id=b.case_item_id
                 AND d.repeat_no=b.repeat_no AND d.role='CANDIDATE'
            JOIN eval_task t ON t.id=b.task_id
            JOIN suite_version s ON s.id=t.suite_version_id
            JOIN case_item c ON c.id=b.case_item_id AND c.suite_version_id=t.suite_version_id
            LEFT JOIN attempt ba ON ba.id=b.final_attempt_id AND ba.status='REPORTED'
            LEFT JOIN attempt da ON da.id=d.final_attempt_id AND da.status='REPORTED'
            LEFT JOIN attempt_result br ON br.attempt_id=ba.id AND br.outcome=b.state
            LEFT JOIN attempt_result dr ON dr.attempt_id=da.id AND dr.outcome=d.state
            WHERE b.task_id=? AND b.role='BASELINE' AND b.repeat_no<=t.repetitions ORDER BY b.id
            """,(rs,n) -> {
                if ("rag-v1".equals(rs.getString("rules_version"))) reasons.add("ARCHIVE_REPLAY");
                var base = side(rs,"b");
                var next = side(rs,"d");
                boolean critical = "CRITICAL".equals(rs.getString("severity"));
                var detail = compare(base,next,critical,scope);
                reasons.addAll(detail.reasons);
                return new Update(base.id,critical,json.encode(detail));
            },task);
        if (updates.size()*2 != total) reasons.add("INSUFFICIENT_EVIDENCE");
        if (updates.stream().noneMatch(Update::critical)) reasons.add("NO_CRITICAL_COVERAGE");
        db.batchUpdate("UPDATE execution SET gate_detail=? WHERE id=?",updates,250,(ps,u) -> {
            ps.setString(1,u.detail);
            ps.setLong(2,u.id);
        });
        return reasons;
    }

    private record Update(long id, boolean critical, String detail) {}
}
