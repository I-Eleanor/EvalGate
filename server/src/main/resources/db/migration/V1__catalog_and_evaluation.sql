CREATE TABLE project (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    adapter_key VARCHAR(64) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE app_version (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    project_id BIGINT NOT NULL,
    label VARCHAR(64) NOT NULL,
    target_ref VARCHAR(64) NOT NULL,
    config_snapshot JSON NOT NULL,
    fingerprint CHAR(64) NOT NULL,
    UNIQUE (project_id, label),
    FOREIGN KEY (project_id) REFERENCES project(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE suite_version (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    project_id BIGINT NOT NULL,
    suite_key VARCHAR(64) NOT NULL,
    revision INT NOT NULL CHECK (revision > 0),
    dataset_hash CHAR(64) NOT NULL,
    rules_version VARCHAR(64) NOT NULL,
    UNIQUE (project_id, suite_key, revision),
    FOREIGN KEY (project_id) REFERENCES project(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE case_item (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    suite_version_id BIGINT NOT NULL,
    case_key VARCHAR(64) NOT NULL,
    input_json JSON NOT NULL,
    expected_json JSON NOT NULL,
    severity ENUM('CRITICAL','NORMAL') NOT NULL,
    fixture_ref VARCHAR(64) NOT NULL,
    replay_policy ENUM('SAFE','NEVER') NOT NULL,
    UNIQUE (suite_version_id, case_key),
    FOREIGN KEY (suite_version_id) REFERENCES suite_version(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE eval_task (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    project_id BIGINT NOT NULL,
    baseline_id BIGINT NOT NULL,
    candidate_id BIGINT NOT NULL,
    suite_version_id BIGINT NOT NULL,
    repetitions INT NOT NULL CHECK (repetitions > 0),
    total INT NOT NULL CHECK (total BETWEEN 2 AND 10000),
    request_key VARCHAR(128) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    trace_id CHAR(32) NOT NULL,
    status ENUM('QUEUED','RUNNING','FINISHED','TIMED_OUT') NOT NULL DEFAULT 'QUEUED',
    created_at DATETIME(3) NOT NULL,
    deadline_at DATETIME(3) NOT NULL,
    gate_policy VARCHAR(64) NOT NULL,
    verdict ENUM('BLOCK','REVIEW','PASS'),
    reasons JSON,
    CHECK (baseline_id <> candidate_id),
    UNIQUE (project_id, request_key),
    INDEX (project_id, created_at, id),
    FOREIGN KEY (project_id) REFERENCES project(id),
    FOREIGN KEY (baseline_id) REFERENCES app_version(id),
    FOREIGN KEY (candidate_id) REFERENCES app_version(id),
    FOREIGN KEY (suite_version_id) REFERENCES suite_version(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE execution (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id BIGINT NOT NULL,
    role ENUM('BASELINE','CANDIDATE') NOT NULL,
    case_item_id BIGINT NOT NULL,
    repeat_no INT NOT NULL CHECK (repeat_no > 0),
    isolation_id CHAR(36) NOT NULL UNIQUE,
    state ENUM('PENDING','RUNNING','RETRY_WAIT','PASS','BUSINESS_FAIL','EXECUTION_ERROR','MISSING') NOT NULL DEFAULT 'PENDING',
    final_attempt_id BIGINT,
    UNIQUE (task_id, role, case_item_id, repeat_no),
    INDEX (task_id, state),
    FOREIGN KEY (task_id) REFERENCES eval_task(id),
    FOREIGN KEY (case_item_id) REFERENCES case_item(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE attempt (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    execution_id BIGINT NOT NULL,
    attempt_no INT NOT NULL CHECK (attempt_no > 0),
    worker_id VARCHAR(64) NOT NULL,
    status ENUM('RUNNING','REPORTED','EXPIRED','ABORTED') NOT NULL,
    started_at DATETIME(3) NOT NULL,
    finished_at DATETIME(3),
    error_code VARCHAR(64),
    UNIQUE (execution_id, attempt_no),
    UNIQUE (execution_id, id),
    FOREIGN KEY (execution_id) REFERENCES execution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

ALTER TABLE execution ADD FOREIGN KEY (id, final_attempt_id) REFERENCES attempt(execution_id, id);

CREATE TABLE attempt_result (
    attempt_id BIGINT PRIMARY KEY,
    payload_hash CHAR(64) NOT NULL,
    outcome ENUM('PASS','BUSINESS_FAIL','EXECUTION_ERROR') NOT NULL,
    assertions_json JSON NOT NULL,
    evidence_json JSON NOT NULL,
    timings_json JSON NOT NULL,
    tokens_in BIGINT,
    tokens_out BIGINT,
    cost DECIMAL(20,8),
    currency CHAR(3),
    pricing_version VARCHAR(64),
    CHECK (JSON_STORAGE_SIZE(evidence_json) <= 65536),
    FOREIGN KEY (attempt_id) REFERENCES attempt(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
