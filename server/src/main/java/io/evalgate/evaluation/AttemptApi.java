package io.evalgate.evaluation;

import java.util.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import io.evalgate.common.Problem;

@RestController
@RequestMapping("/internal/v1")
record AttemptApi(Attempts attempts, @Value("${evalgate.worker-token}") String token) {
    record Claim(@Positive long messageId, @Positive int generation,
                 @NotNull UUID claimId, @NotNull String workerId) {}
    record Result(@Positive long executionId,
                  @NotNull @Pattern(regexp="PASS|BUSINESS_FAIL|EXECUTION_ERROR") String outcome,
                  @NotNull List<@NotNull Map<String,Object>> assertions,
                  @NotNull Map<String,Object> evidence, @NotNull @PositiveOrZero Long durationMs,
                  @Pattern(regexp="[A-Z_0-9]{1,64}") String errorCode, @Null Object usage) {}

    @ModelAttribute("worker")
    String authenticate(@RequestHeader(value="Authorization", defaultValue="") String auth,
                        @RequestHeader(value="X-Worker-Id", defaultValue="") String worker) {
        if (token.isBlank() || !worker.matches("[A-Za-z0-9._-]{1,64}") ||
                !MessageDigest.isEqual(auth.getBytes(StandardCharsets.UTF_8),
                        ("Bearer " + token).getBytes(StandardCharsets.UTF_8)))
            throw new Problem(401, "UNAUTHORIZED", "服务凭证无效");
        return worker;
    }

    @PostMapping("/executions/{id}/claims")
    Map<String,Object> claim(@PathVariable long id, @ModelAttribute("worker") String worker,
                             @Valid @RequestBody Claim claim) {
        if (!worker.equals(claim.workerId())) throw Problem.invalid();
        return attempts.claim(id, claim);
    }

    @GetMapping("/attempts/{id}")
    Map<String,Object> inspect(@PathVariable long id, @ModelAttribute("worker") String worker) {
        return attempts.inspect(id, worker, false);
    }

    @PostMapping("/attempts/{id}/heartbeat")
    Map<String,Object> heartbeat(@PathVariable long id, @ModelAttribute("worker") String worker) {
        return attempts.inspect(id, worker, true);
    }

    @PutMapping("/attempts/{id}/result")
    ResponseEntity<?> result(@PathVariable long id, @ModelAttribute("worker") String worker,
                             @Valid @RequestBody Result result) {
        boolean created = attempts.report(id, worker, result);
        org.slf4j.LoggerFactory.getLogger(AttemptApi.class).info(
                "callback executionId={} attemptId={} workerId={} status={}",
                result.executionId(), id, worker, created ? 201 : 200);
        return ResponseEntity.status(created ? 201 : 200).body(Map.of("attemptId", Long.toString(id)));
    }
}
