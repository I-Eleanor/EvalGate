package io.evalgate.dispatch;

import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public record Outbox(JdbcTemplate db, TransactionTemplate tx) {
    public void plan(long task) {
        db.update("""
            INSERT INTO outbox_event(execution_id,generation)
            SELECT id,generation FROM execution WHERE task_id=?
            """, task);
    }

    public void retry(long execution) {
        db.update("""
            INSERT INTO outbox_event(execution_id,generation,available_at)
            SELECT id,generation,UTC_TIMESTAMP(3)+INTERVAL 1 SECOND FROM execution WHERE id=?
            """, execution);
    }

    record Event(long id, int send, Map<String,Object> body) {}

    Event reserve() {
        return tx.execute(status -> {
            var ids = db.queryForList("""
                SELECT id FROM outbox_event WHERE status IN ('READY','SENDING')
                AND available_at<=UTC_TIMESTAMP(3) ORDER BY available_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
                """, Long.class);
            if (ids.isEmpty()) return null;
            long id = ids.getFirst();
            var body = db.queryForList("""
                SELECT 1 schemaVersion,CAST(o.id AS CHAR) messageId,CAST(t.id AS CHAR) taskId,
                  CAST(e.id AS CHAR) executionId,o.generation,e.role,c.case_key caseKey,e.repeat_no repeatNo,
                  CAST(IF(e.role='BASELINE',t.baseline_id,t.candidate_id) AS CHAR) appVersionId,
                  CAST(t.suite_version_id AS CHAR) suiteVersionId,t.trace_id traceId,o.send_count
                FROM outbox_event o JOIN execution e ON e.id=o.execution_id
                JOIN eval_task t ON t.id=e.task_id JOIN case_item c ON c.id=e.case_item_id
                WHERE o.id=? AND e.state='PENDING' AND e.generation=o.generation
                AND t.deadline_at>UTC_TIMESTAMP(3)
                """, id)
                .stream().findFirst();
            if (body.isEmpty()) {
                db.update("UPDATE outbox_event SET status='CLOSED' WHERE id=?", id);
                return new Event(id, 0, null);
            }
            db.update("""
                UPDATE outbox_event SET status='SENDING',send_count=send_count+1,
                available_at=UTC_TIMESTAMP(3)+INTERVAL 30 SECOND WHERE id=?
                """, id);
            return new Event(id, (int)body.get().remove("send_count")+1, body.get());
        });
    }

    void finish(Event e, boolean sent) {
        db.update("""
            UPDATE outbox_event SET status=?,last_error=?,
            available_at=UTC_TIMESTAMP(3)+INTERVAL ? SECOND
            WHERE id=? AND status='SENDING' AND send_count=?
            """, sent ? "SENT" : "READY", sent ? null : "UNCONFIRMED",
            1 << Math.min(6, e.send()-1), e.id(), e.send());
    }
}
