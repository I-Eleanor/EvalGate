package io.evalgate.evaluation;

import java.util.List;
import org.apache.ibatis.annotations.*;
import io.evalgate.evaluation.TaskService.*;

@Mapper
interface TaskMapper {
    record Previous(long id, String hash) {}

    @Select("SELECT id,request_hash FROM eval_task WHERE project_id=#{project} AND request_key=#{key}")
    Previous previous(long project, String key);

    @Insert("""
        INSERT INTO eval_task(project_id,baseline_id,candidate_id,suite_version_id,repetitions,total,
                              request_key,request_hash,trace_id,created_at,deadline_at,gate_policy)
        VALUES(#{project},#{r.baselineId},#{r.candidateId},#{r.suiteVersionId},#{r.repetitions},#{total},
               #{key},#{hash},#{trace},UTC_TIMESTAMP(3),UTC_TIMESTAMP(3)+INTERVAL 30 MINUTE,'v1')
        """)
    void insert(long project, String key, Request r, String hash, String trace, long total);

    @Select("SELECT LAST_INSERT_ID()")
    long lastId();

    @Insert("""
        <script>
        INSERT INTO execution(task_id,role,case_item_id,repeat_no,isolation_id) VALUES
        <foreach collection="batch" item="u" separator=",">
            (#{id},#{u.role},#{u.caseId},#{u.repeat},#{u.isolation})
        </foreach>
        </script>
        """)
    void insertUnits(long id, List<Unit> batch);

    @Update("""
        UPDATE eval_task SET status='RUNNING'
        WHERE id=#{id} AND status='QUEUED' AND deadline_at>UTC_TIMESTAMP(3)
        """)
    int start(long id);

    @Update("""
        UPDATE execution e JOIN eval_task t ON t.id=e.task_id SET e.state='RUNNING'
        WHERE e.id=#{id} AND e.state='PENDING' AND t.status='RUNNING' AND t.deadline_at>UTC_TIMESTAMP(3)
        """)
    int startUnit(long id);

    @Update("""
        UPDATE execution e JOIN eval_task t ON t.id=e.task_id
        JOIN attempt a ON a.execution_id=e.id JOIN attempt_result r ON r.attempt_id=a.id
        SET e.state=r.outcome,e.final_attempt_id=a.id
        WHERE e.id=#{id} AND a.id=#{attempt} AND a.status='REPORTED'
          AND e.state='RUNNING' AND t.status='RUNNING' AND t.deadline_at>UTC_TIMESTAMP(3)
        """)
    int completeUnit(long id, long attempt);

    @Update("""
        UPDATE eval_task t SET status='FINISHED'
        WHERE t.id=#{id} AND status='RUNNING' AND total=(
            SELECT COUNT(*) FROM execution WHERE task_id=t.id AND final_attempt_id IS NOT NULL
              AND state IN ('PASS','BUSINESS_FAIL','EXECUTION_ERROR'))
        """)
    int finish(long id);
}
