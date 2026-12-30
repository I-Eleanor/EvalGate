package io.evalgate.evaluation;

import io.evalgate.common.Json;
import io.evalgate.catalog.Metrics;
import io.evalgate.catalog.Trajectory;
import io.evalgate.catalog.Rag;
import io.evalgate.catalog.Targets;
import io.evalgate.common.Problem;
import io.evalgate.dispatch.Outbox;
import io.evalgate.evaluation.AttemptApi.Claim;
import io.evalgate.evaluation.AttemptApi.Result;
import java.util.*;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.*;

@Service
public class Attempts {
    private final JdbcTemplate db;
    private final Json json;
    private final Outbox outbox;
    private final org.springframework.transaction.support.TransactionTemplate tx;

    @org.springframework.beans.factory.annotation.Value("${EG_OBSERVER_KEY:}")
    private String observerKey;
    private final Targets targets;
    private final QualityGate gate;

    public Attempts(JdbcTemplate db, Json json, Outbox outbox, Targets targets, QualityGate gate,
                    org.springframework.transaction.support.TransactionTemplate tx) {
        this.targets = targets;
        this.gate = gate;
        this.db = db;
        this.json = json;
        this.outbox = outbox;
        this.tx = tx;
    }

    // Every transition serializes on the execution. Read the DB clock after acquiring the lock.
    private long lock(long id) {
        return Problem.require(db.queryForList("SELECT task_id FROM execution WHERE id=? FOR UPDATE",
                Long.class, id).stream().findFirst().orElse(null));
    }

    @Transactional(isolation=Isolation.READ_COMMITTED)
    public Map<String,Object> claim(long id, Claim c) {
        long task = lock(id);
        var rows = db.queryForList("""
            SELECT e.state,a.claim_id,a.worker_id,CAST(a.lease_until>UTC_TIMESTAMP(3) AS SIGNED) live
            FROM execution e JOIN eval_task t ON t.id=e.task_id
            JOIN outbox_event o ON o.execution_id=e.id AND o.generation=e.generation
            LEFT JOIN attempt a ON a.id=e.current_attempt_id
            WHERE e.id=? AND o.id=? AND e.generation=? AND t.status IN ('QUEUED','RUNNING')
              AND t.deadline_at>UTC_TIMESTAMP(3)
            """, id, c.messageId(), c.generation());
        if (rows.isEmpty()) return Map.of("status","SKIP");
        var row = rows.getFirst();
        if ("PENDING".equals(row.get("state"))) {
            db.update("UPDATE eval_task SET status='RUNNING' WHERE id=? AND status='QUEUED'", task);
            db.update("""
                INSERT INTO attempt(execution_id,attempt_no,worker_id,claim_id,status,started_at,lease_until,deadline_at)
                SELECT ?,?,?,?,'RUNNING',UTC_TIMESTAMP(3),
                  LEAST(deadline_at,UTC_TIMESTAMP(3)+INTERVAL 45 SECOND),
                  LEAST(deadline_at,UTC_TIMESTAMP(3)+INTERVAL 180 SECOND) FROM eval_task WHERE id=?
                """, id,c.generation(),c.workerId(),c.claimId().toString(),task);
            db.update("UPDATE execution SET state='RUNNING',current_attempt_id=LAST_INSERT_ID() WHERE id=?",id);
        } else if (!"RUNNING".equals(row.get("state")) || !(row.get("live") instanceof Number live) || live.intValue()!=1) {
            return Map.of("status","SKIP");
        } else if (!c.claimId().toString().equals(row.get("claim_id")) || !c.workerId().equals(row.get("worker_id"))) {
            return Map.of("status","BUSY");
        }
        return snapshot(id);
    }

    private Map<String,Object> snapshot(long id) {
        var snapshot = db.queryForMap("""
            SELECT 'CLAIMED' status,CAST(a.id AS CHAR) attemptId,e.isolation_id isolationId,
              DATE_FORMAT(a.lease_until,'%Y-%m-%dT%H:%i:%s.%fZ') leaseUntil,
              DATE_FORMAT(a.deadline_at,'%Y-%m-%dT%H:%i:%s.%fZ') deadlineAt,
              DATE_FORMAT(UTC_TIMESTAMP(3),'%Y-%m-%dT%H:%i:%s.%fZ') serverTime,
              v.fingerprint fingerprint,CAST(t.id AS CHAR) taskId,p.adapter_key adapterKey,v.label version,v.target_ref targetRef,v.config_snapshot configSnapshot,
              c.case_key caseKey,c.fixture_ref fixtureRef,c.replay_policy replayPolicy,
              c.input_json inputs,c.expected_json expected,s.rules_version rulesVersion,t.trace_id traceId
            FROM execution e JOIN attempt a ON a.id=e.current_attempt_id JOIN eval_task t ON t.id=e.task_id
            JOIN project p ON p.id=t.project_id JOIN suite_version s ON s.id=t.suite_version_id
            JOIN app_version v ON v.id=IF(e.role='BASELINE',t.baseline_id,t.candidate_id)
            JOIN case_item c ON c.id=e.case_item_id WHERE e.id=?
            """,id);
        json.decode(snapshot,"inputs","expected","configSnapshot");
        if (!"fixture".equals(snapshot.get("targetRef"))) snapshot.put("replayPolicy","NEVER");
        return snapshot;
    }

    private record Owner(long execution, String hash, boolean live) {}

    private Owner owned(long id, String worker) {
        long execution = Problem.require(db.queryForList("SELECT execution_id FROM attempt WHERE id=?",
                Long.class,id).stream().findFirst().orElse(null));
        lock(execution);
        return db.queryForObject("""
            SELECT a.worker_id,r.payload_hash,a.status='RUNNING' AND e.current_attempt_id=a.id
              AND e.state='RUNNING' AND LEAST(a.lease_until,a.deadline_at,t.deadline_at)>UTC_TIMESTAMP(3) live
            FROM attempt a JOIN execution e ON e.id=a.execution_id JOIN eval_task t ON t.id=e.task_id
            LEFT JOIN attempt_result r ON r.attempt_id=a.id WHERE a.id=?
            """, (rs,n) -> {
                if (!worker.equals(rs.getString(1))) throw new Problem(403,"FORBIDDEN","执行者不匹配");
                return new Owner(execution,rs.getString(2),rs.getBoolean(3));
            },id);
    }

    private Problem rejected(long id, String code) {
        LoggerFactory.getLogger(Attempts.class).warn("attemptId={} code={}",id,code);
        return new Problem(409,code,"尝试已失效或结果冲突");
    }

    @Transactional(isolation=Isolation.READ_COMMITTED)
    public Map<String,Object> inspect(long id, String worker, boolean renew) {
        var owner = owned(id,worker);
        if (renew && (!owner.live || db.update("""
                UPDATE attempt SET lease_until=LEAST(deadline_at,UTC_TIMESTAMP(3)+INTERVAL 45 SECOND)
                WHERE id=? AND lease_until>UTC_TIMESTAMP(3)
                """,id)!=1)) throw rejected(id,"STALE_ATTEMPT");
        if (owner.hash != null) return Map.of("status","REPORTED","payloadHash",owner.hash);
        return Map.of("status",owner.live ? "RUNNING" : "STALE");
    }

    @Transactional(isolation=Isolation.READ_COMMITTED)
    public boolean report(long id, String worker, Result r) {
        var owner = owned(id,worker);
        if (owner.execution!=r.executionId()) throw rejected(id,"RESULT_CONFLICT");
        var hash = json.hash(r);
        if (owner.hash!=null) {
            if (!owner.hash.equals(hash)) throw rejected(id,"RESULT_CONFLICT");
            return false;
        }
        if (!owner.live) throw rejected(id,"STALE_ATTEMPT");
        boolean error = "EXECUTION_ERROR".equals(r.outcome());
        if (error!=(r.errorCode()!=null) || r.assertions().stream().anyMatch(a -> !(a.get("passed") instanceof Boolean))
                || (!error && (r.assertions().isEmpty() || "PASS".equals(r.outcome()) !=
                r.assertions().stream().allMatch(a -> Boolean.TRUE.equals(a.get("passed")))))) throw Problem.invalid();
        json.snapshot(Map.of("assertions",r.assertions(),"evidence",r.evidence()));
        Map<String,Boolean> verified = null;
        if (error && (!r.assertions().isEmpty() || !r.evidence().isEmpty())
                && Set.of(Metrics.VERSION,Trajectory.VERSION,Rag.VERSION).contains(snapshot(owner.execution).get("rulesVersion"))) throw Problem.invalid();
        if (!error) {
            try {
                verified = Evidence.verify(json,targets,snapshot(owner.execution),r,observerKey);
            } catch (Problem invalid) {
                LoggerFactory.getLogger(Attempts.class).warn("attemptId={} code=INVALID_EVIDENCE",id);
                throw new Problem(422,"INVALID_EVIDENCE","断言或证据与执行快照不符");
            }
        }
        if (db.update("""
            UPDATE attempt SET status='REPORTED',finished_at=UTC_TIMESTAMP(3),error_code=?
            WHERE id=? AND lease_until>UTC_TIMESTAMP(3)
            """,r.errorCode(),id)!=1) throw rejected(id,"STALE_ATTEMPT");
        db.update("""
            INSERT INTO attempt_result(attempt_id,payload_hash,outcome,assertions_json,evidence_json,timings_json,verified_rules)
            VALUES(?,?,?,?,?,?,?)
            """,id,hash,r.outcome(),json.encode(r.assertions()),json.encode(r.evidence()),
                json.encode(Map.of("durationMs",r.durationMs())), verified == null ? null : json.encode(verified));
        if (!"TIMEOUT".equals(r.errorCode()) || !retry(owner.execution)) {
            db.update("UPDATE execution SET state=?,final_attempt_id=?,current_attempt_id=NULL WHERE id=?",
                    r.outcome(),id,owner.execution);
        }
        return true;
    }

    private boolean retry(long execution) {
        int changed = db.update("""
            UPDATE execution e JOIN case_item c ON c.id=e.case_item_id JOIN eval_task t ON t.id=e.task_id
            JOIN app_version v ON v.id=IF(e.role='BASELINE',t.baseline_id,t.candidate_id)
            SET e.generation=e.generation+1,e.state='PENDING',e.current_attempt_id=NULL
            WHERE e.id=? AND e.generation=1 AND c.replay_policy='SAFE' AND BINARY v.target_ref='fixture'
              AND t.deadline_at>UTC_TIMESTAMP(3)+INTERVAL 1 SECOND
            """,execution);
        if (changed==1) outbox.retry(execution);
        return changed==1;
    }

    public void reconcile() {
        var due = db.queryForList("""
            SELECT e.id FROM execution e JOIN eval_task t ON t.id=e.task_id
            LEFT JOIN attempt a ON a.id=e.current_attempt_id
            WHERE e.state IN ('PENDING','RUNNING') AND
              (t.deadline_at<=UTC_TIMESTAMP(3) OR a.lease_until<=UTC_TIMESTAMP(3))
            """,Long.class);
        for (long id : due) tx.executeWithoutResult(s -> {
            lock(id);
            int expired = db.update("""
                UPDATE attempt a JOIN execution e ON e.current_attempt_id=a.id JOIN eval_task t ON t.id=e.task_id
                SET a.status='EXPIRED',a.finished_at=UTC_TIMESTAMP(3),a.error_code='LEASE_EXPIRED'
                WHERE e.id=? AND a.status='RUNNING' AND LEAST(a.lease_until,t.deadline_at)<=UTC_TIMESTAMP(3)
                """,id);
            if (expired==1 && retry(id)) return;
            db.update("""
                UPDATE execution e JOIN eval_task t ON t.id=e.task_id
                SET e.state='MISSING',e.current_attempt_id=NULL
                WHERE e.id=? AND e.state IN ('PENDING','RUNNING') AND (?=1 OR t.deadline_at<=UTC_TIMESTAMP(3))
                """,id,expired);
        });
        gate.finishReady();
    }
}
