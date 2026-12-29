package io.evalgate.evaluation;

import org.springframework.stereotype.Service;
import io.evalgate.common.Problem;

/** Internal transitions only. The caller owns the transaction with attempt/result writes. */
@Service
record Lifecycle(TaskMapper db, QualityGate gate) {
    void start(long task) { changed(db.start(task)); }
    void startUnit(long execution) { changed(db.startUnit(execution)); }
    void completeUnit(long execution, long attempt) { changed(db.completeUnit(execution, attempt)); }
    void finish(long task) { changed(gate.finish(task)); }

    private static void changed(int rows) {
        if (rows != 1) throw new Problem(409, "INVALID_STATE", "当前状态或结果归属不允许此操作");
    }
}
