# 可靠性、评测与验收计划

本页保留各阶段的验证设计与当时记录。首轮结论见[07 逐项验收](ACCEPTANCE.md)，第二轮见[14 交付](DELIVERY-14.md)。真实模型仅在 [11](MODEL-11.md) 获授权运行，现只做离线复核。设计参数不代表生产容量。

## 故障处理

```mermaid
sequenceDiagram
    participant J as Java
    participant D as MySQL
    participant Q as RabbitMQ
    participant W as Worker
    participant S as SQLite
    J->>D: 同事务写任务、执行单元、待投递事件
    J->>Q: 发布持久化消息
    Q-->>J: 发布确认
    J->>D: 标记已发送
    Q->>W: 投递执行单元
    W->>J: 条件认领并获取快照
    W->>W: 在隔离环境顺序执行多轮场景
    W->>S: 保存脱敏结果
    W->>J: PUT 同一尝试的结果
    J->>D: 事务校验执行权并写结果
    J-->>W: 提交确认
    W->>Q: 消费确认
    W->>S: 清理已提交记录
```

[发布确认与消费确认](https://www.rabbitmq.com/docs/confirms)分别处理发送与消费。目标为至少一次投递、有效结果只入账一次。外部工单或模型调用仍可能产生副作用。

| 故障点 | 首版策略 | 验收证据 |
|---|---|---|
| MySQL 写完，MQ 不可用 | outbox 在原事务内保存，失败退避补发，锁到期可重新获取。发布确认丢失时允许同 ID 再发 | 停 MQ 后提交，再恢复，任务可追踪且只认领一次有效尝试 |
| 同条消息投递两次 | Java 按代次认领。已完成或旧代次确认跳过。有效租约冲突时不重复执行，Java 负责到期核对，禁止立即重入死循环 | 两个 Worker 竞争同一任务，仅一方取得执行权 |
| 结果已提交但响应丢失 | Worker 用 SQLite 中相同载荷重发，Java 先核对结果摘要再判断时效。确认后再清理 | 断开响应，重试不重复计数、计费或建单 |
| Worker 退出 | 原消息重新投递。重启先扫描专属卷并对账。已提交同摘要直接清理，原连接上的投递标签不能跨连接确认。有效尝试先续传，已失效结果保留复核 | 分别在执行中、落盘后、确认后退出，核对尝试历史与副作用 |
| 硬超时、卷丢失或执行权丢失 | 暂停新副作用，Java 查当前结果与外部可验证状态。仅明确可重放且无不确定副作用时生成新代次。未知写入结果标待复核 | 模拟旧结果晚到，不能覆盖新结论。工单状态不明时不重建 |
| 回调重试耗尽、格式非法 | 拒绝当前消息且不重新入队，由死信交换机转入隔离队列。无活跃投递时持久标记待人工核对。保留脱敏结果，禁止从死信直接循环重放 | 死信可定位 taskId、executionId、attemptId（若存在），人工补偿先查原记录 |

### 初始时间预算

- 单场景执行上限 120 秒，另留 60 秒回传窗口。Java 授予 45 秒租约，每 15 秒续租，覆盖执行与回传。硬截止取尝试和整批期限的较早值。整批默认 30 分钟，可按样本数量、配额与并发调整，提交时展示预算。消费确认超时须覆盖正常执行和回传总时长。
- 回传单次超时 5 秒，临时异常最多再试 4 次，间隔 1、2、4、8 秒加抖动，服从剩余时间。技术性场景重试最多再执行 1 次，必须明确允许重放。业务失败不重试。Java 每 15 秒扫描到期租约、过期发件锁与待汇总任务。到期未收到可信结果时先核对，执行权不可由旧 Worker 自行恢复。
- 同一业务请求在故障重放时复用原键。不同 Execution 隔离账号、会话和夹具。基线与候选来自等价快照，独立验收后清理。无法隔离则串行，无法安全复原则停止。多实例靠 Java 统一限制同一非隔离目标的活跃执行数，进程内锁不足以保护共享目标。
- 每 Worker 初始并发与 prefetch 均为 2，多轮交互串行。共享配额按受控目标和账号在实际请求前用 Redis Lua 令牌桶限速，重试也扣令牌。限流不可用时受限目标暂停，超过期限记异常。仅控制 Worker 发出的请求。应用内部模型用量以被测端提供的数据为准。

## AI 应用的独立验证

已静态核对智扫通的[检索指标](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/eval/eval_retrieval.py)、[多轮对照](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/eval/eval_multiturn.py)和[离线回归](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/eval/run_offline_scenarios.py)。复用指标须附数据集、版本、评分定义和参数，不可比时只展示原值。首版不另建知识库、诊断工作流或 LLM 裁判。

| 应用 | 原有测试 | 新增验证假设 |
|---|---|---|
| 智扫通 | [已有工单重放测试](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/tests/test_handoff_diagnosis_link.py#L310-L324)覆盖顺序重复提交与诊断关联 | 在隔离环境中模拟工单提交成功后丢失响应，受控重放原请求，独立查工单增量、诊断关联和可查询性。仅有成功文案不算通过 |
| 旅游规划助手 | [名称校验器](https://github.com/I-Eleanor/tourism_planning/blob/cdeb266687fedfa7c5c0860b66003826397bb408/backend/app/agents/trip_validator.py#L76-L87)和[跨天重复测试](https://github.com/I-Eleanor/tourism_planning/blob/cdeb266687fedfa7c5c0860b66003826397bb408/backend/tests/test_trip_graph.py#L227-L232) | 固定地图样本，比较同 ID 不同别名和同名不同 ID。输出冲突日期与实体证据。无法唯一映射 ID 时证据不足，禁止猜测。另设上游超时组 |

每个场景保存输入摘要、执行版本、夹具指纹、预期、实际、证据引用和复现步骤。独立断言只依赖可观察事实。原测试和平台用相同受控变更作对照，分别记录检出与漏检。模拟注入与真实缺陷分栏，无增量则如实记录。

### 智扫通凭证与工单重放

静态核对版本 695d69d 的[创建、重放和查询路由](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/api/routes/handoff.py#L533-L565)、[已有断言](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/tests/test_handoff_diagnosis_link.py#L310-L324)与[凭证核对逻辑](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/api/handoff_store.py#L570-L589)。接入时重新核对实际版本。未运行该应用。

1. 正常对照组。首次创建 201，仅在内存短暂持有 access_key。以相同用户、会话和 client_message_id 重放原请求，预期 200、同一 ticket_id、idempotent_replay 与 diagnosis_linked 均为 true，且响应中完全没有 access_key 字段。用首次凭证核对用户查询。请求查询串、日志、异常、报告和 SQLite 缓存不得保留该凭证，先确保测试环境访问日志脱敏。
2. 响应丢失组。故障注入需确认首次已提交且客户端未收到响应。重放仍须满足上述重放契约，ticket_id 与独立观察结果一致。用授权的只读测试库或管理员只读渠道核对同一作用域的工单增量为 1、诊断关联和工单可见性。用户凭证查询标记未验证，不从重放中提取凭证或尝试恢复密钥。
3. 缺少凭证直接查询返回 404 符合路由定义，不能据此断言未建单。无法独立验证记执行异常并复核。重复建单、关联错误或重放泄露凭证为业务失败。丢包组不能替代正常对照组。

### 03 离线验收索引

[执行记录](evidence/03.jsonl) 来自代码 62593a2。Windows、Python 3.12.0、单进程串行、仅用内存，未测资源占用。由 [入口](../engine/evalgate/samples.py) 按固定次序编号，编号只在本次运行内有效。版本名表示替身的受控行为。指纹随输入、预期、夹具内容计算，代码行为由提交号定位。逐行对照可忽略 durationMs。

| 行号 | 对照与故障 | 实测结果 |
|---|---|---|
| 1、7 | 工单首次可见、提交后丢包 | 增量均为 1。前者可凭首次凭证查询，后者只读核验，用户查询未验证 |
| 2–4、8–10 | 重复写、关联错误、重放含凭证 | 两组均分别触发 ticket_delta、stored_diagnosis、credential_omitted |
| 5–6、11–12 | 无只读能力、提交超时 | 分别在 snapshot 与 submit 阶段停止，未进入重放 |
| 13–14 | 同名不同 ID、别名同 ID | 前者通过，后者同时满足两天与非空要求，但 poi-1 跨天重复 |
| 15–16 | 名称歧义、上游超时 | 第 2 天第 1 项无法唯一映射，另一个场景在 plan 阶段超时 |

独立测试还覆盖重放含空凭证字段、只读核验中断、无新增记录、不可查询、未知实体等。没有运行原应用测试做对照，不能计算新增缺陷检出率。

### 真实模型配对实验｜会话 06 原设想，11 按单模型授权改为仅变化提示词

- 与离线夹具、模拟故障实验分开。获得预算和隔离环境后，固定留出样本、知识库、工具响应、评分规则和解码参数，首轮只变化模型版本。基线与候选按同一场景和重复号配对，交替执行顺序。预先固定重复数，预算允许时每组至少 3 次。不得用业务失败重试筛掉差结果。
- 记录模型供应方、实际模型标识、提示词与语料指纹、参数、采样种子（若支持）、时间、脱敏证据及用量。区分真实模型加模拟工具与真实应用端到端调用。禁止向模型提交真实个人信息。
- 报告配对通过→失败、失败→通过、未变化、异常与缺失，展示关键退化、完成率、耗时分布、可核验成本和逐次波动。读取已有检索指标时固定 K 和标注集，工具调用以可见轨迹与业务结果交叉核对。缺调用权限或预算时标记未验证，不用模拟替代。

## 对照与门禁

按用例、重复编号配对。检查样本、规则、隔离夹具、可比环境和声明的版本变更。模型或提示词作为预定变量可变化，未受控差异需标注。技术重试不新增分母。

1. **BLOCK**。任一可比关键场景内出现从通过变为失败的断言。两侧均业务失败也逐条核对。即便另有缺失也优先阻断，报告同时列出异常。
2. **REVIEW**。无阻断且有执行异常、缺失、不可比、证据不足、未解决副作用或候选仍有关键失败。运行中不得放行。已恢复的普通网络重试单独展示，不把历史失败算成额外样本。
3. **PASS**。样本齐全、可比、至少覆盖一项关键场景且候选关键规则均通过，展示非关键退化。只给建议，不执行生产部署。

按版本展示计划总数和各类终态数，完成前另列待执行和运行中。通过率为通过数除以计划总数。实际模型重复实验展示样本数、波动和版本配置。小样本结论不外推。模型裁判留至确有开放语义需求且可核对人工评分时评估。

## 可观测性与实验矩阵

结构化日志贯穿 traceId、taskId、executionId、attemptId、messageId、workerId 和代次。HTTP 与 MQ 保持关联，脱敏日志不含密钥、凭证、原始敏感输入。排队、执行、回传分别计时，另记端到端耗时。成本按实际调用去重，区分真实调用与回调重传，记录用量来源、币种和价格版本。缺失显示未知，只汇总可核实部分。

| 组别 | 控制变量与操作 | 输出 |
|---|---|---|
| 扩容 | 同一机器、镜像、固定用例和模拟延迟，1/2/4 Worker，每组预热后至少 3 轮 | 有效执行数/秒、排队与端到端 P50/P95、失败率、CPU/内存 |
| 限流 | 固定共享配额与突发容量，模拟上游对比开关，注入 Redis 中断 | 各实例合计请求曲线、429、等待时间、恢复耗时 |
| 可靠性 | 注入重复投递、MQ 不可用、进程退出、回调丢失、迟到结果 | 重复生效数、未解释丢失数、恢复时间、死信与审计记录 |
| 评测有效性 | 正常、受控业务退化、执行异常三组，标注预期，再与已有检查比较 | 新增检出、漏报、误报、门禁是否符合预期、证据可复现性 |

每份结果附提交、命令、数据版本、资源、并发和原始脱敏记录。禁止把目标值、示例或测试替身数据写成上线成果。

### 04 固定样本与可靠性验收

[测试脚本](../deploy/queue_smoke.py) 通过公开 API 创建 tourism 的 two-days 样本，目标 fixture，地图 map-v1，r1，基线 baseline，候选 alias 或 timeout。每批两个 Execution，一次计划重复。GitHub Actions Ubuntu、MySQL 8.4、RabbitMQ 4、单 Worker 并发 2、预取 2，故障进程独占同一 Worker 卷。命令见 [README](../README.md)。未采集性能或资源指标。

| 实验 | 检查结果与来源 |
|---|---|
| 停止 RabbitMQ 后提交 | [停启日志](https://github.com/I-Eleanor/EvalGate/actions/runs/51969414488) 两批均 pending=2，恢复后各完成 2。alias 一次业务失败，timeout 两次 TIMEOUT，计一项执行异常 |
| 进程在 SQLite 提交后退出 | [中断日志](https://github.com/I-Eleanor/EvalGate/actions/runs/51969726921) 任务 3 重启续传，合计两条 REPORTED |
| Java 返回 201 后、Worker 获取确认前退出 | 同轮任务 4 合计两条 REPORTED，重新提交相同结果没有增加尝试 |
| 认领后进入评测函数即退出 | 同轮任务 5 一条 EXPIRED、两条 REPORTED。只在 SAFE 场景重新投递，保留原分母 |
| 双 Worker 竞争与迟到 | [MySQL 测试](../server/src/test/java/io/evalgate/evaluation/ApiTest.java) 两个线程模拟不同 Worker，一次 CLAIMED、一次 BUSY。通过 SQL 使租约到期，新尝试通过后拒绝旧结果和冲突，NEVER 过期记缺失 |
| 传输与并发 | [Python 测试](../engine/tests/test_worker.py) HTTP 替身丢失认领与 PUT 响应，重发相同内容。8 个并发处理请求同时最多 2 个。拒绝非法事件，503 五次后隔离，401 停止 |

[最终代码复验](https://github.com/I-Eleanor/EvalGate/actions/runs/51969993572) 和[日志摘录](evidence/04.txt)覆盖上述流程。落盘中断组额外向 RabbitMQ 投递同一消息和一条非法消息，尝试总数仍为 2，死信队列就绪消息数为 1。三组重启后均断言 SQLite 待回传行数为 0。

观察范围是平台内尝试和结果。没有向外部应用建单或调用模型，不能推断外部副作用次数、费用或真实业务检出率。

### 05 浏览器与固定样本联调

[代码 b416fce](https://github.com/I-Eleanor/EvalGate/commit/b416fce) · [Actions 52046082444](https://github.com/I-Eleanor/EvalGate/actions/runs/52046082444) · [脱敏日志](evidence/05.txt) · [复现命令](../README.md#浏览器固定样本演示)。Ubuntu 隔离运行，Chrome、nginx、JDK 21、MySQL 8.4、RabbitMQ 4、Python 3.12，单 Worker 并发和预取各 2。固定项目 eg-trip-v1、目标 fixture、基线 baseline、itinerary v1、场景 two-days、map-v1、规则 r1，每版一次。05 新增 reordered，夹具内容及指纹随之变化，03 证据保留当时提交的原值。

| 任务 | 操作与核对 | 实测 |
|---|---|---|
| 1 | 选择 reordered，首次 POST 已提交后在浏览器丢弃响应。刷新后沿用相同参数和键确认 | 202 后返回 200 且 taskId 相同。计划 2，均通过，候选 3 条断言全通过 |
| 2 | 选择 alias，在报告定位新增失败并展开候选证据 | 通过 1，业务失败 1。候选最终尝试 #4 的 cross_day_duplicates 预期 []，实际 poi-1 出现在第 1 和第 2 天。facts.visits 独立列出这两天 |
| 3 | 窄屏选择 timeout，核对两次尝试 | 通过 1，执行异常 1，配对无法比较。#6 历史与 #7 最终结果都为 TIMEOUT，计划仍为 2 |

[浏览器脚本](../web/demo.mjs)逐批检查终态读数、停止轮询、门禁未计算、费用未知、证据内容和页面宽度。四次 POST 返回三个任务。首轮自动化在重新确认按钮点击后立即读响应列表，Java 已返回 200，但脚本只捕获到 202。改为等待进度页出现后再断言。另在本机临时接口替身上延迟重放响应复测。Linux CI 的完整链路结果以上表为准。

本轮只检查固定样本的差异展示和可追溯性。没有验证真实应用缺陷、门禁判定、成本、资源占用或并发性能。

## 09｜本机执行与复核

1. 本机 JDK 21.0.8，server 下 `.\mvnw.cmd -B -ntp clean verify` 13 通过，0 跳过。Testcontainers MySQL 8.4。覆盖改名同指纹、清单拒绝、超 32 字段、超过 1 MiB、敏感字段、错误规则、缺来源与关联、重复提交、外部 SAFE 收紧、三条租约过期不重发。
2. 根目录 `engine/.venv/Scripts/python.exe -m pytest engine -q` 67 通过，含 16 条离线样本 3/7/6、配置漂移、无凭证、越界地址、超时范围、请求超 4096 字节、重复键及缺证。Web 下 npm.cmd run generate、test、run build 通过，11 项测试。根目录 python deploy/verify_06.py 只复算归档。
3. 按 [README](../README.md#受控-http-演示) 使用随机凭证和隔离项目。Compose config -q、up -d --build、python deploy/smoke.py、python deploy/verify_http.py 通过。[逐条结果](HTTP-09.md)。最初两次脚本因标签和图标可访问名称定位失败，修正后重跑，按独立项目和 trace 隔离结果。没有把失败脚本的任务合入最终批次。
4. `npm.cmd --prefix web run demo` 固定样本首次及重新载入均通过，同键 202 → 200。任务 33–35 验证双通过、新增失败、两次超时计一项。另在同一独占栈运行 `python deploy/queue_smoke.py --interrupt-broker --crash`，任务 20–24 验证停启、死信、重复与中断。暂存后和回调提交后中断各两次 REPORTED，执行中断一条 EXPIRED、两条 REPORTED。最终镜像更新后的完整故障流程由 CI 重跑。对照 Compose 项目名，使用两个配置 down -v --rmi local，检查项目标签无容器和卷。

[首轮 09 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52302501458) 的第二个 HTTP 任务预期 1/1，页面实际 2/0。服务日志显示候选部署一直为 correct。原脚本只等通用成功文案，不能定位选错发生在登记还是提交。改为等待匹配显示名和引用的回执，核对登记 POST、候选卡片、任务两侧 ID 以及当前报告标题。移除以查询更新时间重新挂载表单的行为，避免刷新重置选择。保留原断言。

修正后另起空库，未载入固定样本时，临时队列先于 Spring 首次发件绑定交换机会收到 NOT_FOUND。核对交换机名、类型与持久化参数后，脚本先幂等声明同一交换机，仍由 Java 创建正式路由并投递。空库直接运行 python deploy/verify_http.py，任务 1–8、16 条收件与重传核对通过。此轮编号与原归档分开。

## 10｜验收记录

2026-12-28，输入 e01c987。完整命令及分组见[实测](APPS-10.md)。本机 Windows、JDK 21、Python 3.12、Node 24、Docker Linux、Google Chrome。

- server 下 mvnw.cmd -B -ntp verify 13 项，engine 下 pytest -q 71 项，pytest -q ../deploy/targets/test_online.py 6 项。Web npm.cmd test 11 项、npm.cmd run build 通过。python deploy/verify_06.py 复算历史归档。原提交分别用 git archive 临时副本运行 python -B -m pytest -q --disable-warnings --tb=no，工单 tests/test_handoff_diagnosis_link.py 10 通过 2 警告，行程 backend 下 tests/test_trip_graph.py 94 通过 18 警告。仅运行这两个文件。
- 独立 09 栈使用 29061–29063。smoke.py、npm.cmd --prefix web run demo 任务 1–3、verify_http.py 任务 4–11、queue_smoke.py --interrupt-broker --crash 任务 12–16 通过。停启后恢复、超时两次计一项，暂存和已提交中断各两次 REPORTED，执行中断一次 EXPIRED 两次 REPORTED，死信与暂存清空核对通过。本地该栈在新增上游错误码处理前构建，最终提交全链路回归以 CI 为准。
- 双应用栈使用 29161–29163，加载新 Worker。verify_apps.py 与 check_apps.py 通过。Chrome、实际收件、独立观测、重传、MySQL、清理详见[26 条记录](evidence/10-apps.jsonl)。CI 只复算双应用记录并测适配边界。未访问生产或真实模型，未做门禁与正式压测。

## 11｜2026-12-29 真实模型效果对照

- 基线 a0866a9，Actions 52323803614 成功。先查 DashScope 列表 401，未推理。用户指定 DeepSeek Flash 并批准两提示配置合计 0.20 元。DeepSeek 列表 200。按 [8cda1c4 封存方案](MODEL-11.md)执行，实验栈 29461–29463。编号 0 控制组发现并发乱序，串行复验两种次序后才运行付费组。python deploy/run_model.py 传入新输出路径、授权摘要和本机凭证文件路径，任务 6–17，24 个不同调用号、24 次回传重放 200。MySQL 联查 task、execution、attempt、attempt_result 和已发送 outbox，最终 24 条逐一匹配。模型栈日志、MySQL 导出、暂存库与归档未检出该模型密钥。
- python deploy/check_model.py 复算两侧 12/12，12 对未变化。逐次时间、缓存和价格详见[报告](MODEL-11.md)。engine 下 pytest -q 71 项、pytest -q ../deploy/test_model.py 13 项、pytest -q ../deploy/targets/test_online.py 6 项通过。python deploy/verify_06.py 通过。
- 29361–29363 先后用于两个隔离栈，均从空卷启动。verify_apps.py 首次受日期校验影响中止，隔离时钟修正后完整重跑，check_apps.py 复核 13 批 26 次，12 通过、3 业务失败、11 执行异常。未重跑原仓库单测。独立 HTTP 栈 smoke.py、npm --prefix web run demo、verify_http.py、queue_smoke.py --interrupt-broker --crash 通过，任务 1–16。最后执行中断恢复为一次 EXPIRED、两次 REPORTED。无压测或部署。

首次交付 f270867 的 [CI 52428014035](https://github.com/I-Eleanor/EvalGate/actions/runs/52428014035) 在 verify_http.py 第 88 行失败。eg-primary 的 slow 与 stable 收件 JSON 相连，尝试 12、13 共占一行。ThreadingHTTPServer 的 print 内容与换行之间存在并发窗口。仅对示例服务单条日志写入加锁，保留并发请求和严格逐行解析。两线程模拟收件得到两条独立 JSON。后续 CI 沿用相同断言和 11 离线复算，不重复推理。

## 12｜2026-12-29 门禁与报告

Windows，复用本机 Linux Docker 29.10.2 与 Chrome。输入 main 3203a77，远端一致，[CI 52428613646](https://github.com/I-Eleanor/EvalGate/actions/runs/52428613646) 成功。所有命令从根目录执行，Python 测试使用引擎虚拟环境。

| 验收项 | 实际命令与结果 |
|---|---|
| 构建 | server 下 mvnw.cmd -B -ntp clean verify，最初 14 项，新增旧任务与规则边界测试后在临时源码副本复验 17 项全部通过，含 Testcontainers MySQL。npm.cmd --prefix web run generate、test、run build 通过，Web 12 项 |
| Python | python -m pytest -q engine 71 项，python -m pytest -q deploy/targets/test_online.py deploy/test_model.py 共 20 项。engine 下 python -m evalgate.samples 为 3 通过、7 业务失败、6 执行异常。python deploy/verify_06.py、check_apps.py 和 check_model.py 复算通过，11 的 24 次仍为 12 对未变化，按 side 分组。未调用模型 |
| 历史升级 | git archive 3203a77 解到临时目录，构建旧 JAR，独占 HTTP 栈 29311–29313 运行 python deploy/queue_smoke.py 产生两份报告。停止旧 worker、server，原卷换新版构建，Flyway 日志确认 V2 → V3。node web/gate-demo.mjs legacy 1 2 检查旧建议、配对门禁为空并展示历史提示 |
| 工作台 | docker compose 使用 compose.yaml 和 http.yaml，config -q、up -d --build、python deploy/smoke.py 通过。npm.cmd --prefix web run demo 任务 3–5，python deploy/verify_http.py 任务 6–13。独立示例 16 条实际收件，其他服务 other 虽双通过但环境不同，判 REVIEW |
| 门禁 | python deploy/verify_gate.py 任务 14–23，见[逐批表](GATE-12.md)。10 批 15 对，重传 28 个有效结果，含过期拒绝，重启 server 后数据库、报告、Chrome 同值。补强状态检查并调整筛选框后以最终 JAR 和前端再次执行任务 29–38，全过。复读首轮十份报告仍相同。Chrome 复核 390 和 1366 像素宽度 |
| 队列 | python deploy/queue_smoke.py --interrupt-broker --crash 任务 24–28。停启后 BLOCK、REVIEW。暂存中断与回调确认丢失各两次 REPORTED，执行中断一条 EXPIRED 两条 REPORTED，均保留 BLOCK。检查死信和暂存清空 |
| 双应用 | 另用 apps.yaml，端口 29371–29373，按 [10](APPS-10.md) 跑 smoke.py、verify_apps.py 与 check_apps.py。复用独立固定提交实验环境，13 批 26 执行，12 通过、3 业务失败、11 执行异常。Chrome 逐批检查，MySQL 共 3 BLOCK、8 REVIEW、2 PASS。仅模拟依赖，未重跑原项目完整测试 |
| 清理及限制 | 按项目标签核实，分别 down -v --rmi local，两套栈均无残留容器、网络、卷。保留 Docker 后台与独立应用依赖。未做正式压测、生产回退、生产发布或真实费用验证。远端 CI 以交付 SHA 的 Actions 为准 |

## 13｜2026-12-29 受控 HTTP 复验

Windows、Docker Desktop Linux Server 29.10.2，按 README 使用本机 JDK 21、Python 3.12、uv 0.14.0、Node 24 和指定 Chrome。开始时 git status -sb 干净，git ls-remote origin refs/heads/main 与 HEAD 均为 3b9fac8，最新 [Actions 52452758908](https://github.com/I-Eleanor/EvalGate/actions/runs/52452758908) 成功。直连失败后使用已有本机代理，仅对命令生效。各栈使用独立随机凭证、端口、空卷和项目名。

| 范围 | 实际执行与结果 |
|---|---|
| Java 和 Web | server 下 mvnw.cmd -B -ntp -o clean verify，Testcontainers MySQL 等 17 项通过，JAR 构建成功。web 下 npm.cmd ci --offline --prefix ../contracts、npm.cmd ci --offline、npm.cmd run generate、git diff --exit-code -- src/api.gen.ts、npm.cmd test、npm.cmd run build 成功，12 项。保留用户 npm store 配置告警 |
| 旧库与 Chrome | git archive 3203a77 到临时目录，旧 JAR、worker 和全新 29411–29413 栈运行旧 queue_smoke.py 生成两批报告。停止旧 worker、server，当前 compose.yaml + http.yaml 原卷 up -d --build，Flyway V3 迁移日志确认。smoke.py 通过。node web/gate-demo.mjs legacy 1 2 在升级后和后续重启后各一次，旧门禁为空 |
| 固定样本与 HTTP | npm.cmd --prefix web run demo 任务 3–5。python deploy/verify_http.py 任务 6–13，16 份绑定副本与实际收件，逐项重传。python deploy/verify_gate.py 任务 14–23，十批矩阵、28 条重传、迟到拒绝、server 重启、数据库、API 和 Chrome 同值 |
| 队列 | python deploy/queue_smoke.py --interrupt-broker --crash 任务 24–28。MQ 恢复到观察终态分别 18969、34312 ms，落盘后、提交后、执行中退出分别 8906、6797、68672 ms。末项 1 EXPIRED、2 REPORTED。python deploy/observe.py 5 能读到同一执行两代 TIMEOUT，消费者 1、死信 1、无积压或暂存。全栈共 27 FINISHED、1 TIMED_OUT |
| 双应用 | 29421–29423，独立 apps.yaml 栈。按 [10](APPS-10.md) 以引擎虚拟环境执行 smoke.py、verify_apps.py 和 check_apps.py，复用两份固定提交的独立依赖。13 批 26 项，12 通过、3 业务失败、11 异常，3 BLOCK、8 REVIEW、2 PASS。消费、暂存及应用目录清理通过。未修改原仓库，未重跑其完整测试 |
| 可观测性和故障 | 未校验的 message_id 在畸形消息日志中复现合成标记，修复并加测试。29431–29433 首次七组故障执行后，汇总遗漏 sql 导入，未收作正式数据。修复后用 29451–29453 新项目从空库完整重跑，实际结果见[逐项对账](OBSERVE-13.md)。14 条有效消息，12 项结果，2 项明确过期，重复生效及未解释丢失均 0 |
| 性能准备 | 29441–29443 预跑 4 实例，96 次收件通过，验证 Compose stats 与独占卷后清理。另建空库 29461–29463，用最终 perf13.py 预热、轮转和对照，独立于预跑数据。所有实验均为合成输入和本机内网传输 |

### 13 复算及边界

- engine 下 uv sync --locked --offline、uv run --frozen pytest -q 通过 75 项。uv run --frozen python -m evalgate.samples 输出 3 通过、7 业务失败、6 异常。部署测试 targets/test_online.py 6 项，test_model.py 和 test_observe.py 合计 23 项通过。覆盖鉴权失败非零退出、日志标记、限流不可用无出站和归档变异。
- python deploy/verify_06.py、引擎环境下 check_apps.py、check_model.py 离线通过。会话 11 的 24 条真实调用按 side 复核，两侧各 12/12，12 对不变，未见业务改善，无新增调用或费用授权。
- python deploy/fault13.py、python deploy/perf13.py 与 python deploy/check13.py 通过。[原始数据和计算口径](OBSERVE-13.md)。1/2/4 实例各三轮，每批 96 项，中位 12.02/21.50/22.54 项每秒。单独不限流组 48/96 被拒，合计 1056 个操作全部对上。未把单机实验写作生产能力。

清理前，正式性能栈的 4 个消费者、全部独占暂存、队列和活动任务已核实，积压、未确认、死信及未回传均为 0。逐项目执行 down -v --rmi local（扩容组包含 --profile trial），核对 Compose 标签及 eg13 前缀，容器、网络、卷无残留。保留 Docker 后台和原有应用实验依赖。CI 状态以交付 SHA 对应的 Actions 为准。

## 14｜2026-12-29 最终验收

[命令和环境](REPRODUCE-14.md) · [PRD、路线图与 A1–A12 对照](DELIVERY-14.md) · [构建摘录](evidence/14/build.txt) · [六套栈](evidence/14/stacks.jsonl)。

- 干净 4801487 构建 Java 17 项、Python 75 项、Web 12 项和 29 项部署测试，OpenAPI 类型无漂移。新归档检查与四项内存变异测试单独通过。首轮最终版样本和 06 独立应用驱动各自去耗时后 16/16、10/10 相同。03 的旧夹具摘要差异见复现说明。
- 默认栈 3 批 Chrome、5 批队列。MQ 恢复至观察终态 21000/21047 ms，落盘后、已提交、执行中退出分别 7891/18313/66938 ms。19 尝试、18 条结果、16 个不同最终尝试。保留注入死信 1，工作积压和暂存 0。
- HTTP 8 批、16 条收件与回调重传对应，另加 240 项跨页任务。双应用实跑 26 项，12/3/11/0。门禁十批 2 PASS、6 REVIEW、2 BLOCK。升级栈旧报告保留空建议，新任务正常判定，恢复栈独立读回备份。清理按 Compose 项目标签复查。
- 11 只复算，按 side 各 12/12，12 对未变。13 七组和性能仅复算，另实际运行诊断。未复用模型授权。CI 范围见[工作流](../.github/workflows/ci.yml)。

## 16｜批量发布与历史可追溯性

[测试矩阵和实际命令](DATASETS-16.md) · [原始记录节选](evidence/16) · [远程 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52537947140)。新增真实 MySQL 失败回滚、竞争写入、逐行校验和 Chrome 三批对账。保留原有任务分母并按最终尝试匹配收件，重启后重新比较全部配对摘要。

## 17｜通用评测器与指标契约

按 [17 实测清单](METRICS-17.md) 和 [签名协议](../contracts/metrics-v2.md) 复验。Chrome 检查指标表、引用、分母和门禁，verify_metrics.py 逐项核对 MySQL、报告和独立收件。旧实验仅离线复算。

## 18｜Agent 轨迹评测

按[验收记录](TRAJECTORY-18.md)复跑。新增 python deploy/verify_trajectory.py，逐执行联查 Chrome、报告、MySQL、签名和工具账本。缺证时仅在任务结束后独立对账，禁止反填原报告。历史实验仅离线复算。

## 19｜RAG 与语义评分

本次实测 9 对手算与 28 对存档，两轮 Chrome、SQL、签名与报告一致，5 份报告重启前后摘要相同。四条人工判断仅与模拟器对照。现有回归和逐项证据见下。 [协议](../contracts/rag-v1.md) · [操作与验收](RAG-19.md)

## 20｜模型实验准备

预注册、真实双模型、独立消融、初始裁判和复测、用量和门禁均已执行。首轮裁判未通过输出契约，复测合规。人工盲核 4/24，20 条缺失。开发样本与 280 条真实主实验观测分开核对。CI 仅复算脱敏存档并跑模拟链路。 [协议](../contracts/study-v1.md) · [实测与未验证项](STUDY-20.md)
