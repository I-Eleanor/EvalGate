# 数据模型与事务设计

会话 02 的 [Flyway V1](../server/src/main/resources/db/migration/V1__catalog_and_evaluation.sql) 已建前八张表。eval_task.total 固定计划分母。execution 的 (id, final_attempt_id) 组合外键约束最终尝试归属。下表为完整目标，[Flyway V2](../server/src/main/resources/db/migration/V2__dispatch.sql) 增加代次、当前尝试、认领、租约、硬截止和发件箱，并为旧 PENDING 行补建事件。MySQL 8.4 InnoDB、utf8mb4、UTC 毫秒时间。平台内主键 BIGINT，HTTP 与消息中的 ID 使用十进制字符串。幂等键按大小写精确匹配。核心查询字段使用类型化列，JSON 仅存不可变配置、输入、规则和有大小上限的脱敏证据。

## 关系与索引

| 表 | 核心字段 | 唯一性与查询 |
|---|---|---|
| project | id, code, name, adapter_key | code 唯一 |
| app_version | id, project_id, label, target_ref, config_snapshot, fingerprint | 项目内 label 唯一。快照含代码提交、模型、提示词、知识库和配置版本，仅记录凭证引用 |
| suite_version | id, project_id, suite_key, revision, dataset_hash, rules_version | 项目、suite_key、revision 联合唯一 |
| case_item | id, suite_version_id, case_key, input_json, expected_json, severity, fixture_ref, replay_policy | 版本内 case_key 唯一，场景保留完整多轮步骤 |
| eval_task | id, project_id, baseline_id, candidate_id, suite_version_id, repetitions, request_key, request_hash, trace_id, status, created_at, deadline_at, gate_policy, gate_scope, verdict, reasons | UNIQUE(project_id, request_key)，索引(project_id, created_at, id) |
| execution | id, task_id, role, case_item_id, repeat_no, isolation_id, state, generation, current_attempt_id, final_attempt_id, gate_detail | UNIQUE(task_id, role, case_item_id, repeat_no)，隔离标识唯一，索引(task_id, state) |
| attempt | id, execution_id, attempt_no, worker_id, claim_id, lease_until, deadline_at, status, started_at, finished_at, error_code | UNIQUE(execution_id, attempt_no)，claim_id 唯一，索引(status, lease_until) |
| attempt_result | attempt_id, payload_hash, outcome, assertions_json, evidence_json, timings_json, verified_rules, tokens_in, tokens_out, cost, currency, pricing_version | attempt_id 主键。每次尝试最多一份不可变结果。成本 DECIMAL，可空 |
| outbox_event | id, execution_id, generation, status, available_at, send_count, last_error | UNIQUE(execution_id, generation)，索引(status, available_at)，事件 ID 同时是消息 ID |

一个项目有多个应用版本和用例集版本。任务固定两个同项目的不同版本、一个已冻结的用例集版本和门禁规则。角色 BASELINE/CANDIDATE 通过任务映射版本。每个 Execution 包含多次 Attempt，最终结果只能指向所属执行的一次有效尝试。外键限制删除历史引用，跨表归属由事务校验。已发布版本不可原地修改。数据清理仅针对隔离夹具，验收报告不含原始密钥或对话隐私。

## 事务边界

1. **提交**。验证版本、正数重复次数、用例非空和执行数量上限。按规范化请求体生成摘要。短事务写任务、批量写执行行及首代 outbox。并发唯一键冲突后回滚，再读原任务并比较摘要。任何中途错误整批回滚。02 用测试替身验证，04 切换持久化发件箱。
2. **投递**。短事务锁定一批到期事件后释放连接，事务外发 MQ。发布确认且未发生无法路由退回才标已发送。失败退避，发布进程崩溃后回收超时锁。重复投递沿用原事件 ID 和代次。
3. **认领**。按执行 ID、代次与可认领状态条件更新并创建 Attempt，同事务绑定 current_attempt_id。认领响应丢失时同一 claim_id 返回原尝试，其他消费者不能接管有效租约。消息重投不自动新增尝试。
4. **结果**。先按 attempt_id 查已有结果，内容相同直接确认。新结果必须校验执行归属、当前尝试、租约和截止时间，事务写结果并更新 Attempt 与 Execution。业务失败直接终结，允许重试的技术异常在同一事务递增代次并写新 outbox。只有事务提交后才返回成功。过期和冲突仅留脱敏审计，不能改写有效结果。
5. **汇总**。按 task_id 汇总执行行，避免所有 Worker 竞争更新同一个任务计数。Java 在最终提交后的独立事务中锁任务行，校验预期总数与终态数，对新任务同时写入门禁、原因和配对证据引用，详见本页末节。定时扫描补做漏掉的汇总。超时未完成项先标缺失，再汇总。结果按 final_attempt_id 计一次，费用汇总仍为设计目标。

## 状态语义

- Task 从 QUEUED 到 RUNNING 再到 FINISHED，超时收尾为 TIMED_OUT。门禁单独取 BLOCK、REVIEW 或 PASS，运行中为空。
- Execution 从 PENDING 到 RUNNING，技术重试在同一事务直接回到 PENDING，由发件箱控制可发送时间。终态为 PASS、BUSINESS_FAIL、EXECUTION_ERROR 或 MISSING。已知异常归 EXECUTION_ERROR，截止时仍无可信结论归 MISSING。
- Attempt 从 RUNNING 到 REPORTED、EXPIRED 或 ABORTED。REPORTED 只说明收到结果，业务结论看 outcome。有效租约过期后先进入核对流程，再决定是否创建新一代任务。
- 04 的 SQLite 仅存 attempt、trace、payload、digest 和 state。退避次数在当前进程中计数，重启重新对账。每个 Worker 一份，不承担全局调度。

## 04 实际实现与设计差异

- outbox_event 从冻结的版本和场景重建定位消息，避免复制 JSON。READY 与 SENDING 复用 available_at 作为下次发送时间和锁到期时间。每次取一行，FOR UPDATE SKIP LOCKED，30 秒超时。send_count 同时校验发布者身份，防止旧确认覆盖新一轮状态。未确认退避 1 至 64 秒。成功为 SENT，过期或已失去投递意义为 CLOSED。
- 认领、续租、回传及补偿先锁 execution，再取数据库时间。claim_id、lease_until 与 deadline_at 可空兼容 02 测试数据。新认领必须写全。current_attempt_id 与 final_attempt_id 都通过组合外键限制归属。只允许 SAFE 的首次 TIMEOUT 或丢失租约再发一代。首次已回传的异常保留在历史，第二次再超时则终结。租约耗尽且无可信结果记 MISSING。
- 04 用每 15 秒独立扫描汇总任务，全部终结且含 MISSING 为 TIMED_OUT，否则为 FINISHED。门禁字段保留空值。回调提交与任务终态之间可能有短暂窗口。

## 09｜沿用 V2

不改历史迁移。app_version.config_snapshot 保存公开映射摘要、部署标识、协议、超时和重放上限或固定样本的行为标签与夹具摘要。fingerprint 覆盖适配器键、目标引用和快照。HTTP 用例入库前将策略收紧为 NEVER，dataset_hash 使用实际保存的场景。execution.isolation_id 作为独立操作键。attempt_result 保留来源、关联、摘要和白名单事实。旧指纹不能新建任务，历史报告只读，演示从新库开始。未做存量生产升级。

## 10｜证据关联

无迁移。沿用 V2 的任务、执行、尝试、结果和发件箱。外部 JSONL 中 taskId、execution、received.attemptId、message 分别对应这四个实体的任务、执行、尝试、发件箱主键。received.receipt 对应执行 isolation_id。traceId 由同一任务的两侧共享。MySQL 保存平台预期、断言和结果，独立工单快照、行程投影、清理与负向探测只在[脱敏实验记录](evidence/10-apps.jsonl)。不保存访问凭证。

## 11｜无模式迁移

每对创建单场景单重复任务，数据库 repeat_no 均为 1。跨批重复号取场景 input.iteration。通过 task_id、execution.id、final_attempt_id 和 isolation_id 与外部回执关联。应用版本按 targetRef 识别实验侧。模型用量与脱敏调用号仅存于[外部归档](evidence/11-model.jsonl)，attempt_result 的 usage 沿用 HTTP 空值。清理独占卷后由归档复核。

## 12｜Flyway V3 与终态一致性

[V3](../server/src/main/resources/db/migration/V3__quality_gate.sql) 只增加三个可空列，不重写 V1、V2 及已有证据。

- eval_task.gate_scope 在计划时冻结允许的变更范围。新任务写 gate_policy=gate-v2。旧 v1 任务即使升级后收尾也只更新状态，不反推建议。
- attempt_result.verified_rules 是 Java 校验快照、来源、事实、规则全集和结果后写入的规则名到布尔值的 JSON 映射。异常与历史结果不补写。与原断言同事务插入且不可覆盖。仅收尾用，避免为每个配对重新解析全部事实。
- execution.gate_detail 只存在于已计算的 BASELINE 行。利用唯一键 (task_id,role,case_item_id,repeat_no) 找到唯一候选。JSON 保存两侧最终尝试号、错误码、配对变化、原因和规则列表。两侧 execution.final_attempt_id 仍受组合外键约束。缺失时通过执行号查过期历史。

扫描先找满足分母的批次，再逐批开启事务，锁定尚未结束的任务行并复核终态数。按最终尝试联查 REPORTED 结果，分批写入配对，最后一次更新 status、verdict 和 reasons。事务回滚不暴露半份报告。并发扫描者获得锁时已结束则跳过。任务摘要只含去重代码，证据随配对分页。

升级前备份数据库并停止旧写端，使用新 JAR 启动 Flyway 后再恢复消费者。禁止混跑两版收尾逻辑。回退需要恢复升级前备份与匹配的程序、卷和凭证，不能把旧二进制直接指向已产生新数据的库。本机用含两批旧报告的隔离卷验证 V2 → V3，未验证生产回退。

## 13｜只读对账，无迁移

继续使用 Flyway V3。任务的 trace_id 由两侧共享，按任务和执行号定位，再以 (execution_id, generation) 找 outbox_event，以 (execution_id, attempt_no) 找同代尝试。outbox_event.id 即 messageId。send_count 包含未确认的投递，不能据此计数实际业务调用。有效结果沿 final_attempt_id 到 attempt_result，EXPIRED 保留 started_at、finished_at 和 LEASE_EXPIRED，不能填充成成功。

[诊断查询](../deploy/observe.py)只读。积压年龄从 eval_task.created_at 计算，可能含发布前等待、重试与扫描时间。available_at 用于调度和锁过期，不能当作入队时刻。暂存 pending 只展示 state、attempt、trace。先核查原卷和 worker_id，再决定如何处理。不要直接更新状态或复制载荷。

实验目标的 SQLite effects 以 receipt 为主键，值为 attempt 和 trace，写入提交后才输出收件行。独立连接按只读方式复核。仅位于隔离目标的 tmpfs，随容器销毁。未知副作用需另有可信业务记录。故障实验只在旧结果组将一条测试租约推进到当前数据库时间，未写入判定、报告或有效结果。

## 14｜已收尾历史记录的迁移验证

[实跑步骤](REPRODUCE-14.md#v2-升级与独立恢复) · [结果](evidence/14/upgrade.json)。3203a77 在 V2 写入 2 批、4 个执行、5 次尝试。停写备份后原卷升 V3，另建 2 批再重启。独立空库恢复 V2 并用旧 JAR 读取成功。无新增迁移。

## 16｜版本唯一性与内容身份

沿用 V3。suite_version 的 (project_id, suite_key, revision) 唯一索引决定发布胜者，case_item 的 (suite_version_id, case_key) 约束单版用例。dataset_hash 沿用 Json.hash 对实际保存的 Scenario 列表计算 SHA-256，包含等级、夹具、重放策略。对象键顺序和排版无关，行序参与摘要。复用时还要匹配 rules_version。

[导入入口](../server/src/main/java/io/evalgate/catalog/ImportApi.java)的已有版本查询只用于快速重传。竞争落败须先退出 Catalog.publish 的事务，再读取已提交版本。只有摘要与规则一致才能复用原 ID。插入期间任何错误均回滚，唯一键异常且没有已提交版本时保留原异常。自增 ID 可能有空洞。平台没有修改或删除已发布版本的接口，数据库管理员仍需限制直接写入。任务按 suite_version_id 与 case_item_id 引用快照，不按最大修订号解析。

## 17｜通用评测器与指标契约

沿用 V3。suite_version.rules_version 冻结 metrics-v2，case_item.expected_json 保存指标规范。attempt_result.assertions_json 持久化指标和引用，evidence_json 保存已签名观测，verified_rules 只写 Java 重算的布尔映射。异常的规则列为 SQL NULL。历史行不回填。命令行核验中文先 SET NAMES utf8mb4。

## 18｜Agent 轨迹评测

沿用 Flyway V3，不更新旧行。suite_version.rules_version 固定 trajectory-v1，case_item.expected_json 冻结目标依赖与写入预期。attempt_result 的 evidence_json 保存签名事件及写入，assertions_json 保存逐项定位，verified_rules 保存六个布尔值。缺证时前两者为空，后者 SQL NULL。报告按 execution.final_attempt_id 左连接，保留未收到结果的计划执行。演示 SQLite 的 runs、calls、reservations 只属于外部工具服务，与平台 MySQL 分离。

## 19｜RAG 与语义评分

沿用 V3。suite_version 保存规则版本和数据摘要，case_item.input_json 冻结双侧排名、来源与可选语义输入，expected_json 保存 K 和标注。attempt_result 保存签名事实、精确排名和布尔核验结果，报告按 final_attempt_id 读取，不更新历史行。 [协议](../contracts/rag-v1.md) · [操作与验收](RAG-19.md)

## 20｜模型实验准备

沿用 eval_task.gate_scope、case_item.input_json 和 attempt_result.evidence_json，不迁移或重写旧记录。存档调用量保存在 facts.output.measurement。保留平台回放耗时，不将存档估算额写成平台扣款。 [协议](../contracts/study-v1.md) · [实测与未验证项](STUDY-20.md)
