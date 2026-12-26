package io.evalgate.evaluation;

import org.springframework.context.event.EventListener;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.TransactionTemplate;
import io.evalgate.common.Problem;

/** Only in the test classpath. Never performs network I/O. */
class StubExecutor {
    private final JdbcTemplate sql;
    private final Lifecycle lifecycle;
    private final TransactionTemplate tx;
    volatile boolean fail;
    volatile int planned;

    StubExecutor(JdbcTemplate sql, Lifecycle lifecycle, TransactionTemplate tx) {
        this.sql = sql;
        this.lifecycle = lifecycle;
        this.tx = tx;
    }

    @EventListener
    void planned(TaskService.Planned event) {
        if (fail) {
            planned = sql.queryForObject("SELECT COUNT(*) FROM execution WHERE task_id=?", Integer.class, event.taskId());
            throw new Problem(503, "TEMPORARILY_UNAVAILABLE", "injected failure");
        }
    }

    long report(long unit, String outcome) {
        return tx.execute(status -> {
            lifecycle.startUnit(unit);
            sql.update("""
                INSERT INTO attempt(execution_id,attempt_no,worker_id,status,started_at,finished_at,error_code)
                VALUES(?,1,'stub','EXPIRED',UTC_TIMESTAMP(3),UTC_TIMESTAMP(3),'TIMEOUT'),
                      (?,2,'stub','REPORTED',UTC_TIMESTAMP(3),UTC_TIMESTAMP(3),NULL)
                """, unit, unit);
            long attempt = sql.queryForObject("SELECT id FROM attempt WHERE execution_id=? AND attempt_no=2",
                    Long.class, unit);
            sql.update("""
                INSERT INTO attempt_result(attempt_id,payload_hash,outcome,assertions_json,evidence_json,timings_json)
                VALUES(?,SHA2(?,256),?,JSON_ARRAY(JSON_OBJECT('actual',?)), '{"source":"stub"}','{"durationMs":8}')
                """, attempt, outcome, outcome, outcome.equals("PASS") ? 2 : 1);
            lifecycle.completeUnit(unit, attempt);
            return attempt;
        });
    }
}
