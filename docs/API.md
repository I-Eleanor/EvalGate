# 通信协议 v1｜09 受控 HTTP

优先采用[09 契约和复现](HTTP-09.md)。以下 02–05 示例保留演进背景，echo、sandbox 等未登记配置不再开放。公开目录和内部结果接口路径沿用。POST / PUT 需要 Content-Length，未提供返回 411，超过 1 MiB 返回 413。GET /api/v1/projects/targets 返回按目标引用索引的公开快照，未配置返回空对象。版本 POST 原样提交所选快照，禁止添加地址、请求头和凭证字段。内部 claim 增加 taskId、fingerprint。有效结果缺证返回 422 INVALID_EVIDENCE，基础类型或结论不合法返回 400。冲突与过期仍为 409。旧记录不回填。

## 历史约定

01 运行范围仅含 Java `GET /actuator/health` 和 FastAPI `GET /health`，健康契约为 HTTP 200 和 `{"status":"UP"}`。下述业务协议以后续阶段实现与契约测试为准。

## 02 已实现的公开接口

下表的公开路径均已接入，另有 GET /projects/{id}/suites/{suite}/cases。版本与用例集创建后冻结。列表按数字 ID 升序，cursor 为上一页 nextCursor。目录 POST 返回 201 和字符串 id。标识重复返回 409 ALREADY_EXISTS，跨项目或空用例集提交任务返回 422 INVALID_SUITE。任务键为 1–128 位 ASCII 字母、数字或 . _ : -，区分大小写。任务创建后的 traceId 保持不变，每次 HTTP 请求有自己的 X-Trace-Id。

按顺序发送以下 JSON。将上一步返回的 id 代入路径。两次版本创建须使用不同 label，替换快照即可。adapterKey、targetRef、fixtureRef 只接收符号标识，02 不解析也不访问目标。configSnapshot、input、expected 只放脱敏对象，单项最多 64 KiB。服务端拦截常见凭证字段名，无法识别任意文本中的秘密。

```json
{"code":"echo","name":"回声测试","adapterKey":"echo"}
```

```json
{"label":"v1","targetRef":"sandbox","configSnapshot":{"commit":"abc","model":"fixture","prompt":"p1","knowledge":"k1","config":"c1"}}
```

```json
{"suiteKey":"smoke","revision":1,"rulesVersion":"r1","cases":[{"caseKey":"echo","input":{"steps":["a","b"]},"expected":{"count":2},"severity":"CRITICAL","fixtureRef":"empty","replayPolicy":"SAFE"}]}
```

每版 1–500 个场景，severity 取 CRITICAL 或 NORMAL，replayPolicy 取 SAFE 或 NEVER。任务按两个角色 × 场景数 × repetitions 展开，最多 10,000 个执行单元。截止时间默认 30 分钟，02 不主动调度或超时收尾。摘要返回 total、completed、passed、businessFailed、executionErrors、missing、pending、running。completed 含所有终态，missing 单列，不能当作通过。

报告路径只读已保存的信息。运行中返回 409 REPORT_NOT_READY，终态返回 task 与分页 pairs，按场景和重复号列出两侧状态、执行 ID、夹具引用和严重性。可由 ID 回查版本、场景和尝试详情。门禁结果见下方会话 12 约定，费用未知。04 已实现内部回调与消息，05 已接入浏览器轮询。

## 浏览器 → Java

同源 `/api/v1`，UTF-8 JSON，字段统一 camelCase，时间为 UTC ISO 8601，耗时毫秒，ID 和金额按字符串传输。前端从 OpenAPI 生成类型，fetch 统一处理错误。列表返回 items 和 nextCursor，默认 20 条，上限 100 条。服务端返回 X-Trace-Id，任务创建后保留任务 traceId 供后续追踪。

| 路径（省略前缀） | 方法 | 用途 |
|---|---|---|
| /projects | GET、POST | 列表和创建，提交 code、name、adapterKey |
| /projects/{id}/versions | GET、POST | 应用版本。提交 label、targetRef、configSnapshot |
| /projects/{id}/suites | GET、POST | 固定场景集，提交 suiteKey、revision、rulesVersion、cases |
| /projects/{id}/tasks | GET、POST | 历史与新建任务，POST 必带 Idempotency-Key |
| /tasks/{id} | GET | 状态、计划数、完成数、分类计数、traceId 和 verdict |
| /tasks/{id}/executions | GET | 按 role、state、caseKey 分页过滤 |
| /executions/{id}/attempts | GET | 历次尝试、断言、预期、实际、脱敏证据和耗时 |
| /tasks/{id}/report | GET | 任务摘要与分页配对。终态门禁结论和理由随任务保存，耗时和断言另查尝试 |

**新建示例**。POST /api/v1/projects/10/tasks，Idempotency-Key 由浏览器在一次提交时生成，超时重试沿用，用户主动再跑时生成新键。

```json
{"baselineId":"31","candidateId":"32","suiteVersionId":"71","repetitions":3}
```

首次成功返回 202 和 Location，以下为含 100 个场景的示例。相同键相同请求返回 200 和原任务当前摘要，内容不同返回 409。前端保存待确认的提交键及请求摘要，避免刷新或网络重试产生新任务。

```json
{"taskId":"900","status":"QUEUED","total":600,"completed":0,"verdict":null,"traceId":"0123456789abcdef0123456789abcdef"}
```

运行页只轮询摘要，前台每 2 秒一次，避免重叠请求。页面隐藏暂停，恢复时立即刷新。失败时退避至最多 15 秒，保留最后读数并提示数据可能过期。任务结束停止轮询，按需加载报告和失败详情。首版没有双向实时交互，不维护 WebSocket 或 SSE 连接。

## Java → RabbitMQ → Worker

持久化直连交换机 evalgate.v1，路由 execution.run，持久化队列 evalgate.execution.v1，异常隔离至 evalgate.execution.dlq.v1。启用消息持久化、mandatory、发布确认和手动消费确认。以下为结构示例。

```json
{"schemaVersion":1,"messageId":"801","taskId":"900","executionId":"901","generation":1,"role":"BASELINE","caseKey":"sample-001","repeatNo":1,"appVersionId":"31","suiteVersionId":"71","traceId":"0123456789abcdef0123456789abcdef"}
```

消息只带定位信息。Worker 认领后从 Java 获取权威执行快照，不从队列取凭证。允许 v1 增加可选字段，缺必填项、未知主版本或非法类型进死信并告警。破坏性改动升级路由、Schema 和契约样本。Java 与 Python 共用 JSON 正反例，验证未知字段、重复和过期行为。

## Worker → Java

仅限本机或隔离网络 `/internal/v1`，使用独立服务凭证，凭证由环境注入。Java 绑定 Worker 身份与尝试，核对执行权。所有请求透传 X-Trace-Id。

| 方法与路径 | 语义 |
|---|---|
| POST /executions/{id}/claims | 传 messageId、generation、workerId、claimId。返回 attemptId、leaseUntil、deadlineAt、隔离标识、版本与场景快照、可重放策略。已终结或旧代次返回 SKIP，活跃冲突返回 BUSY，不执行 |
| POST /attempts/{id}/heartbeat | 仅当前持有者可续租，不能越过本次尝试或整批截止时间 |
| PUT /attempts/{id}/result | attemptId 是回传幂等键，回传相同内容时不改变时间戳、用量或结果。首次提交 201，相同内容 200 |
| GET /attempts/{id} | 恢复时核对有效性、提交状态和已接收摘要，避免盲目重放 |

```json
{"executionId":"901","outcome":"BUSINESS_FAIL","assertions":[{"rule":"expected_count","expected":1,"actual":2,"passed":false}],"evidence":{"observedCount":2},"durationMs":1350,"usage":null}
```

示例表示业务事实不符合预期，HTTP 层仍可正常接收。执行异常回传 EXECUTION_ERROR、errorCode 和脱敏说明，Java 依据场景重放策略决定是否重试。以上数值为示例。

## 错误语义

```json
{"code":"IDEMPOTENCY_CONFLICT","message":"同一提交键对应不同请求","traceId":"0123456789abcdef0123456789abcdef","retryable":false}
```

400 INVALID_REQUEST，401/403 身份或权限失败，404 NOT_FOUND，409 IDEMPOTENCY_CONFLICT、STALE_ATTEMPT、RESULT_CONFLICT 或 REPORT_NOT_READY，422 INVALID_VERSION_PAIR，429 RATE_LIMITED，503 TEMPORARILY_UNAVAILABLE。仅网络异常、408、429 和暂时性 5xx 有界重试，尊重 Retry-After。无效凭证暂停消费并告警。冲突或过期回调隔离核对，不当作成功，不盲重试。

## 04 已实现的内部调用约定

Compose 注入独立的 WORKER_TOKEN。每个请求带 Authorization（Bearer 加服务令牌）、X-Worker-Id 和 X-Trace-Id。未配置凭证时内部请求拒绝，启用调度还要求非空令牌。当前为可信 Worker 组共用服务令牌，workerId 用于归属校验，不能防止持令牌的实例冒用另一实例身份。服务端不向消息或回调日志写入令牌。

- 消息字段以 [Event](../engine/evalgate/worker.py) 和[正例](../contracts/execution.v1.json)为准。允许新增字段。AMQP message_id 必须等于 messageId。[反例](../contracts/invalid.v1.json)主版本无效。非法消息 reject 且不重新入队。
- 认领传 UUID claimId。CLAIMED 响应包括 attemptId、serverTime、leaseUntil、deadlineAt、isolationId、traceId、adapterKey、caseKey、version（版本 label）、targetRef、configSnapshot、fixtureRef、inputs、expected、rulesVersion、replayPolicy。只解析 targetRef=fixture。重试同一请求复用 claimId。SKIP 与 BUSY 均确认本次投递，租约由 Java 扫描。
- 心跳返回 RUNNING。GET 返回 RUNNING、STALE 或 REPORTED，最后一种含 payloadHash。恢复时由 Java 对重复 PUT 计算规范化摘要，SQLite 摘要只检查本地字节完整性。成功的 PUT 响应含字符串 attemptId。usage 目前只能为 null。durationMs 非负，成功或业务失败要求非空断言且 passed 与结论一致，异常要求 errorCode。断言和证据合计最多 64 KiB。
- 04 实际回传仅对网络失败、408、429、500、502、503、504 退避，最多 5 次。支持秒数形式的 Retry-After，超过 15 秒停止本轮。401/403 停止消费，保留本地记录。超时或拒收时见[恢复步骤](KNOWN_ISSUES.md)。

## 05 浏览器实际使用范围

[OpenAPI 子集](../contracts/browser.yaml) 覆盖样本登记、目录、任务、执行、报告和尝试，未覆盖未用的场景列表及内部路由。以 Java 为状态源。ID 及 cursor 保持十进制字符串。报告返回 `{task, pairs: {items, nextCursor}}`。按每页 100 条读取至末页，配对数乘二须等于原始计划数。v1 历史报告只给状态差异。新报告读取 Java 保存的配对变化。耗时在单次尝试的 `timings.durationMs`，0 与未知分开显示。

浏览器在当前标签页的 sessionStorage 保存一份待确认任务的项目、请求参数与 UUID。无有效响应时刷新可用相同参数确认，成功后清除。明确的 400、404、409、422 返回表单。主动创建新任务使用新键。目录登记按 code、label 和套件版本逐步补齐，不参与任务幂等。

前台每 2 秒取摘要，隐藏时暂停，恢复可见后刷新。请求在途时停计时。暂时错误保留读数并退避，最长 15 秒。Retry-After 超过 15 秒时暂停自动轮询，等建议时间后手动刷新。非暂时错误需人工处理。仅 FINISHED、TIMED_OUT 开始读取报告。差异和配对链接形如 `/#/tasks/2?pair=3`，pair 值为该配对的基线 executionId。

## 10｜受控目标的执行异常

浏览器、Java、消息和回调结构沿用 09。目标仍须返回 200 application/json，并回显相同 deployment、receipt。业务输出带 output。无法形成业务观测时省略 output，返回顶层 errorCode。匹配回执的 TIMEOUT 表示测试服务报告上游超时，传输超时也归入 TIMEOUT，需结合外部收件区分。INSUFFICIENT_EVIDENCE、未知错误码、错误码和输出并存、错误回执均按缺证处理。错误响应不能提供成功断言。仍只发送一次。见[应用字段和证据](APPS-10.md)。

## 11｜受控分流实验

沿用 http-v1 与 equals-v1。input 为 {"scenario":731,"iteration":1} 形式，output 仅含整数 route，replayPolicy=NEVER。部署引用 base、hint 各自绑定配置摘要前 48 位，完整 config 是外部实验指纹，fingerprint 是平台版本指纹。外部 JSONL 以 case、repeat、side 标识样本，taskId、traceId、attemptId、receipt、execution 对接平台，platformRole 只表示当批提交位置。sent、callId、model、usage、ms、at 来源于驱动，platformMs 来源于尝试。route 为去空白后投影，outputHash 保留原字符串摘要。实际费用未知用 null。幂等 PUT 不会增加样本。查看[逐次证据](evidence/11-model.jsonl)。

## 12｜质量门禁与报告

[浏览器契约](../contracts/browser.yaml)与[生成类型](../web/src/api.gen.ts)以 Java 为准。提交请求、幂等键、消息及 Worker 协议不变。POST 首次 202、同键同请求 200 都返回当前 Task。任务详情、历史与终态 GET /api/v1/tasks/{id}/report 的 task 共享同一组字段。

| 字段 | 语义 |
|---|---|
| gatePolicy | 旧 v1 或新 gate-v2。与用例集 rulesVersion 分开 |
| gateScope | FIXTURE_LABEL 允许样本行为标签变化。HTTP_DEPLOYMENT 允许同环境的部署变化。ENVIRONMENT_MISMATCH 超出边界。历史为 null |
| verdict | PASS、REVIEW、BLOCK 或 null。运行中与未计算的旧任务为空 |
| reasons | 去重原因代码数组，顺序不代表优先级。与 verdict 一起写入，未计算为 null |

报告仍以 baselineExecutionId 为游标。未结束返回 409 REPORT_NOT_READY，即使 completed 已等于 total。新字段 pairs.items[].gate 为 GateDetail，历史为 null。以下是[任务 14](evidence/12-gate.jsonl)第一对的摘录。

```json
{"caseKey":"length","severity":"CRITICAL","repeatNo":1,"baselineExecutionId":"27","candidateExecutionId":"28","baselineState":"PASS","candidateState":"BUSINESS_FAIL","gate":{"change":"REGRESSED","reasons":["NEW_CRITICAL_FAILURE"],"baselineAttemptId":"29","candidateAttemptId":"31","baselineError":null,"candidateError":null,"regressed":["m"],"recovered":[],"persistent":[]}}
```

- change 取 REGRESSED、IMPROVED、UNCHANGED 或 INCOMPARABLE。regressed、recovered、persistent 分别列出新增失败、已修复、持续失败的规则。不可比时三个数组均为空。NORMAL 仍返回变化，不产生关键失败原因。
- reasons 的关键类为 NEW_CRITICAL_FAILURE、PERSISTING_CRITICAL_FAILURE。不可比类为 TIMEOUT、MISSING、EXECUTION_ERROR、INSUFFICIENT_EVIDENCE、ENVIRONMENT_MISMATCH。任务另有 NO_CRITICAL_COVERAGE 或 CRITICAL_PASSED。详见[策略](GATE-12.md)。
- 从两侧字符串 executionId 查 GET /api/v1/executions/{id}/attempts，按对应的字符串 attemptId 取最终断言、预期、实际与 evidence。无有效尝试时引用为 null。baselineError、candidateError 保留最终错误码。超时计入执行异常，缺失单列。费用未知。
- 首次有效 PUT 为 201，同载荷重传为 200，未被接受且失效的尝试返回 409 STALE_ATTEMPT，已提交但内容改变返回 409 RESULT_CONFLICT。重复读取、PUT 和重启均不重新计算已保存的建议。

## 13｜关联日志与诊断契约

浏览器 OpenAPI、execution.v1、认领及结果 JSON、对外 http-v1 头和响应均兼容原版。令牌桶参数属于部署配置，不接受用户传入。没有向浏览器暴露管理接口。单次执行使用的时长 durationMs 包含启用时的限流等待，不含创建至认领、暂存与回调。超出取令牌预算仍记 TIMEOUT，需用 quota timeout 日志与目标收件区分网络超时。

| 事件 | 关联方式 |
|---|---|
| Java publish | traceId、taskId、executionId、messageId、generation、send、confirmed。false 时按原 ID 补发 |
| Worker 认领及 duplicate | 认领行关联任务、代次、消息、尝试和 workerId。SKIP 或 BUSY 跳过，不执行目标 |
| Worker quota、saved、delivered | traceId、attemptId 定位等待、结果落盘、是否来自启动恢复。grantUs 是 Redis 时间，waitMs 用单调时钟 |
| 目标收件 | X-Trace-Id、X-Attempt-Id、Idempotency-Key 对应 traceId、attemptId、receipt。13 的 write 是测试账本状态，201 表示新增，409 重复键，429 拒绝。正常 HTTP 响应仍为 200 |
| Java callback、finalized | executionId、attemptId、workerId、201 或 200。拒绝见 attemptId 和错误码。finalized 记录 taskId 与汇总事务用时 |

运行 python deploy/observe.py 可读 queues、active 和 journal，组件不可读取时对应值为 null。追加十进制任务号逐行返回每代投递及尝试，SQL 空值显示为字符串 NULL。见[追踪示例](OBSERVE-13.md)。

## 14｜兼容检查

[13 条旧 GET 的比较范围](evidence/14/upgrade.json)包括任务、报告、执行、尝试和目录。旧任务迁移后新增 gateScope 和 gate 均为 null。当前 Chrome 能区分旧报告与 gate-v2。[分页检查](../web/pages-demo.mjs)读取 100+20 对并下钻末页证据。未改变接口。

## 16｜http-v1 数据集

沿用同源前缀。请求体直接传 [JSONL](../web/public/dataset.jsonl) 字节，Content-Type 为 application/x-ndjson。保留 Content-Length 限制，超过 1,048,576 字节为 413。仅 http-v1 项目可用。项目不存在 404，固定样本项目 400。

- POST `/projects/{project}/suites/preview` 返回 200。成功含 cases、datasetHash 和空 errors。失败仅给 errors 中的 line（从 1 开始）和固定提示 message，cases 为空，datasetHash 为 null。首行允许一个 UTF-8 BOM，支持 LF、CRLF 和可选的结尾换行。空白行拒绝，超过 500 行定位到 501 即停止。
- POST `/projects/{project}/suites/import?suiteKey=units&revision=1&datasetHash=...` 重传完整文件。标识与 caseKey 沿用 1–64 位 ASCII 字母数字开头，后续可含点、下划线和短横线。禁止敏感标识。revision 范围 1–2147483647。无效参数 400，文件错误 422 返回预览错误结构。PREVIEW_CHANGED 和 VERSION_CONFLICT 均为 409，分别需要重新确认文件和另选修订号。首次 201、同内容 200，响应含字符串 id、datasetHash 和布尔 created。
- 每行恰含 caseKey、severity、input、expected。等级 CRITICAL 或 NORMAL。两对象各 1–32 个字段，名称按 Targets.fields 校验，值限有符号 32 位整数或布尔。拒绝敏感字段、重复 JSON 属性、重复用例标识和行尾额外值。服务端固定 equals-v1、none、NEVER。
- 版本列表和逐版用例沿用 GET suites 及 suites/{suite}/cases。比较只读同一项目与 suiteKey 下两个版本，浏览器读取全部分页后按大小写敏感的 caseKey 配对。原 JSON POST suites 仍创建一次，重复返回 409。任务协议不变。

[契约](../contracts/browser.yaml) · [操作与验证](DATASETS-16.md)

## 17｜通用评测器与指标契约

JSONL 的 preview 与 import 增加可选 rulesVersion，默认 equals-v1。metrics-v2 两次必须一致，错误的版本返回 400，预览发现非法规则按行提示，发布 422。报告每条断言增加可选 evidenceRef。[输入、签名与断言](../contracts/metrics-v2.md)。

## 18｜Agent 轨迹评测

JSONL 预览及发布支持 rulesVersion=trajectory-v1。数据规范、HTTP 签名和步骤引用见[协议](../contracts/trajectory-v1.md)。GET /api/v1/tasks/{id}/report 的轨迹配对新增 trajectory=true、baselineMetrics 和 candidateMetrics。后两者取最终已核验规则，缺证为 null 或缺省。工作台取完所有分页后按侧和指标统计，筛选不改变分母。旧套件不返回这三个字段。尝试详情沿用原接口。

## 19｜RAG 与语义评分

预览和发布传 rulesVersion=rag-v1。report 配对增加 ragPlan、baselineRank、candidateRank，后两项为最终尝试断言数组，异常可为空。尝试增加 archive 冻结输入。任务门禁理由增加 ARCHIVE_REPLAY。旧协议不返回回放数据。 [协议](../contracts/rag-v1.md) · [操作与验收](RAG-19.md)

## 20｜模型实验准备

两侧同环境模型存档新增 gateScope STUDY_REPLAY。报告读取最终观测的 baselineStudy 与 candidateStudy。用量和时延限定为来源观测值，缺证不补零。部署 study-a/b 对应封存基线/候选，工作台重复次数传 1，实验重复号见 measurement.iteration。HTTP、队列和尝试接口保持不变。 [协议](../contracts/study-v1.md) · [实测与未验证项](STUDY-20.md)
