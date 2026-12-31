package io.evalgate.evaluation;

import java.util.List;
import java.util.Map;
import org.apache.ibatis.annotations.*;
import io.evalgate.common.Page.Window;

@Mapper
interface Queries {
    String SUMMARY = """
        SELECT CAST(t.id AS CHAR) taskId, CAST(t.project_id AS CHAR) projectId,
               CAST(t.baseline_id AS CHAR) baselineId, CAST(t.candidate_id AS CHAR) candidateId,
               CAST(t.suite_version_id AS CHAR) suiteVersionId, t.repetitions,t.status,t.total,
               t.trace_id traceId,t.gate_policy gatePolicy,t.gate_scope gateScope,t.verdict,t.reasons,
               DATE_FORMAT(t.created_at,'%Y-%m-%dT%H:%i:%s.%fZ') createdAt,
               DATE_FORMAT(t.deadline_at,'%Y-%m-%dT%H:%i:%s.%fZ') deadlineAt,
               COUNT(IF(e.state IN ('PASS','BUSINESS_FAIL','EXECUTION_ERROR','MISSING'),1,NULL)) completed,
               COUNT(IF(e.state='PASS',1,NULL)) passed,
               COUNT(IF(e.state='BUSINESS_FAIL',1,NULL)) businessFailed,
               COUNT(IF(e.state='EXECUTION_ERROR',1,NULL)) executionErrors,
               COUNT(IF(e.state='MISSING',1,NULL)) missing,
               COUNT(IF(e.state='RUNNING',1,NULL)) running,
               COUNT(IF(e.state IN ('PENDING','RETRY_WAIT'),1,NULL)) pending
        FROM eval_task t JOIN execution e ON e.task_id=t.id
        """;

    @Select(SUMMARY + " WHERE t.id=#{id} GROUP BY t.id")
    Map<String,Object> summary(long id);

    @Select(SUMMARY + """
        WHERE t.project_id=#{project} AND t.id>#{w.cursor} GROUP BY t.id ORDER BY t.id LIMIT #{w.fetch}
        """)
    List<Map<String,Object>> history(long project, Window w);

    @Select("""
        <script>
        SELECT CAST(e.id AS CHAR) executionId,e.role,c.case_key caseKey,c.severity,e.repeat_no repeatNo,
               e.state,CAST(e.final_attempt_id AS CHAR) finalAttemptId,
               CAST(IF(e.role='BASELINE',t.baseline_id,t.candidate_id) AS CHAR) appVersionId
        FROM execution e JOIN case_item c ON c.id=e.case_item_id JOIN eval_task t ON t.id=e.task_id
        WHERE e.task_id=#{task} AND e.id>#{w.cursor}
        <if test="role != null">AND e.role=#{role}</if>
        <if test="state != null">AND e.state=#{state}</if>
        <if test="caseKey != null">AND c.case_key=#{caseKey}</if>
        ORDER BY e.id LIMIT #{w.fetch}
        </script>
        """)
    List<Map<String,Object>> executions(long task, Window w, String role, String state, String caseKey);

    @Select("""
        SELECT CAST(b.id AS CHAR) baselineExecutionId,CAST(d.id AS CHAR) candidateExecutionId,
               c.case_key caseKey,c.severity,b.repeat_no repeatNo,b.state baselineState,d.state candidateState,
               c.fixture_ref fixtureRef,c.replay_policy replayPolicy,b.gate_detail gate,
               s.rules_version reportProtocol,br.verified_rules baselineMetrics,dr.verified_rules candidateMetrics,
               IF(t.gate_scope='STUDY_REPLAY',JSON_EXTRACT(br.evidence_json,'$.facts.output.measurement'),NULL) baselineStudy,
               IF(t.gate_scope='STUDY_REPLAY',JSON_EXTRACT(dr.evidence_json,'$.facts.output.measurement'),NULL) candidateStudy,
               IF(s.rules_version='rag-v1',c.expected_json,NULL) ragPlan,
               IF(s.rules_version='rag-v1',br.assertions_json,NULL) baselineRank,
               IF(s.rules_version='rag-v1',dr.assertions_json,NULL) candidateRank
        FROM execution b JOIN execution d ON d.task_id=b.task_id AND d.case_item_id=b.case_item_id
             AND d.repeat_no=b.repeat_no AND d.role='CANDIDATE'
        JOIN eval_task t ON t.id=b.task_id
        JOIN case_item c ON c.id=b.case_item_id JOIN suite_version s ON s.id=c.suite_version_id
        LEFT JOIN attempt_result br ON br.attempt_id=b.final_attempt_id
        LEFT JOIN attempt_result dr ON dr.attempt_id=d.final_attempt_id
        WHERE b.task_id=#{task} AND b.role='BASELINE' AND b.id>#{w.cursor} ORDER BY b.id LIMIT #{w.fetch}
        """)
    List<Map<String,Object>> pairs(long task, Window w);

    @Select("SELECT id FROM execution WHERE id=#{id}")
    Long execution(long id);

    @Select("""
        SELECT CAST(a.id AS CHAR) attemptId,a.attempt_no attemptNo,a.worker_id workerId,a.status,
               DATE_FORMAT(a.started_at,'%Y-%m-%dT%H:%i:%s.%fZ') startedAt,
               DATE_FORMAT(a.finished_at,'%Y-%m-%dT%H:%i:%s.%fZ') finishedAt,
               a.error_code errorCode,r.outcome,IF(s.rules_version='rag-v1',c.input_json,NULL) archive,c.expected_json expected,r.assertions_json assertions,
               r.evidence_json evidence,r.timings_json timings,r.tokens_in tokensIn,r.tokens_out tokensOut,
               CAST(r.cost AS CHAR) cost,r.currency,r.pricing_version pricingVersion
        FROM attempt a JOIN execution e ON a.execution_id=e.id JOIN case_item c ON c.id=e.case_item_id
        JOIN suite_version s ON s.id=c.suite_version_id
        LEFT JOIN attempt_result r ON r.attempt_id=a.id
        WHERE e.id=#{execution} AND a.id>#{w.cursor} ORDER BY a.id LIMIT #{w.fetch}
        """)
    List<Map<String,Object>> attempts(long execution, Window w);
}
