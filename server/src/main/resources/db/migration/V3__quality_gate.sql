-- Existing v1 tasks and unverified results keep NULL. Never infer evidence during migration.
ALTER TABLE eval_task ADD gate_scope VARCHAR(32);
ALTER TABLE attempt_result ADD verified_rules JSON;
ALTER TABLE execution ADD gate_detail JSON;
