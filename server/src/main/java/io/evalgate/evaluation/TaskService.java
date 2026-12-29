package io.evalgate.evaluation;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import jakarta.validation.constraints.Positive;

import org.springframework.context.ApplicationEventPublisher;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import io.evalgate.catalog.Catalog;
import io.evalgate.common.Json;
import io.evalgate.common.Problem;

@Service
record TaskService(Catalog catalog, TaskMapper db, Json json, TransactionTemplate tx,
                   ApplicationEventPublisher events, io.evalgate.dispatch.Outbox outbox) {
    record Request(@Positive long baselineId, @Positive long candidateId,
                   @Positive long suiteVersionId, @Positive int repetitions) {}
    record Submission(long taskId, boolean created) {}
    record Planned(long taskId) {}
    record Unit(String role, long caseId, int repeat, String isolation) {}

    Submission submit(long project, String key, Request request, String trace) {
        if (!key.matches("[A-Za-z0-9._:-]{1,128}")) throw Problem.invalid();
        String hash = json.hash(request);
        var previous = db.previous(project, key);
        if (previous != null) return replay(previous, hash);
        try {
            return tx.execute(status -> create(project, key, request, hash, trace));
        } catch (DuplicateKeyException race) {
            // The failed transaction must end before reading the winning commit.
            var winner = db.previous(project, key);
            if (winner == null) throw race;
            return replay(winner, hash);
        }
    }

    private Submission replay(TaskMapper.Previous previous, String hash) {
        if (!hash.equals(previous.hash()))
            throw new Problem(409, "IDEMPOTENCY_CONFLICT", "同一提交键对应不同请求");
        return new Submission(previous.id(), false);
    }

    private Submission create(long project, String key, Request r, String hash, String trace) {
        var plan = catalog.plan(project, r.baselineId(), r.candidateId(), r.suiteVersionId());
        long total = 2L * plan.cases().size() * r.repetitions();
        if (total < 2 || total > 10000) throw Problem.invalid();
        db.insert(project, key, r, hash, trace, total, plan.scope());
        long id = db.lastId();
        List<Unit> batch = new ArrayList<>(250);
        for (long caseId : plan.cases()) {
            for (int repeat = 1; repeat <= r.repetitions(); repeat++) {
                for (String role : List.of("BASELINE", "CANDIDATE")) {
                    batch.add(new Unit(role, caseId, repeat, UUID.randomUUID().toString()));
                }
                if (batch.size() == 250) {
                    db.insertUnits(id, batch);
                    batch.clear();
                }
            }
        }
        if (!batch.isEmpty()) db.insertUnits(id, batch);
        outbox.plan(id);
        // Only synchronous, local transactional listeners. No network calls here.
        events.publishEvent(new Planned(id));
        return new Submission(id, true);
    }
}
