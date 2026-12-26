ALTER TABLE execution
    ADD generation INT NOT NULL DEFAULT 1,
    ADD current_attempt_id BIGINT,
    ADD FOREIGN KEY (id,current_attempt_id) REFERENCES attempt(execution_id,id);

ALTER TABLE attempt
    ADD claim_id CHAR(36) UNIQUE,
    ADD lease_until DATETIME(3),
    ADD deadline_at DATETIME(3),
    ADD INDEX (status,lease_until);

CREATE TABLE outbox_event (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    execution_id BIGINT NOT NULL,
    generation INT NOT NULL,
    status ENUM('READY','SENDING','SENT','CLOSED') NOT NULL DEFAULT 'READY',
    available_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    send_count INT NOT NULL DEFAULT 0,
    last_error VARCHAR(64),
    UNIQUE (execution_id,generation),
    INDEX (status,available_at),
    FOREIGN KEY (execution_id) REFERENCES execution(id)
) ENGINE=InnoDB;

INSERT INTO outbox_event(execution_id,generation)
SELECT id,generation FROM execution WHERE state='PENDING';
