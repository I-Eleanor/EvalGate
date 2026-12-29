# 会话 06｜系统测试、部署与性能

2026-12-27 · main · 05 基线 89e6814 · [实验代码和原始记录 f0bd7e9](https://github.com/I-Eleanor/EvalGate/commit/f0bd7e9e312c602695164d1306f00aaf067e72e6)。从仓库根目录执行 `python deploy/verify_06.py` 可离线复算和核对归档。下面按实验对象分开读。

| 对象 | 真实运行的部分 | 受控部分和限制 |
|---|---|---|
| 两个实际应用 | 固定上游提交，独立 Python 子进程，智扫通 ASGI 路由、诊断和工单 SQLite，旅游助手 LangGraph、解析与事实校验 | 固定多轮状态、地图、模型草案及故障。只走 EvalGate Python 引擎，未把这两个环境开放给浏览器或共享队列 |
| Compose | 两套新项目、真实服务和存储，Chrome、队列、进程故障、扩容、Redis Lua | 联调用内存样本，性能用固定延迟与模拟 HTTP 服务。全部在本机，不是公网部署 |
| 真实模型 | 未验证，未发起调用 | 无已确认预算。仅核对凭证变量存在，未验证有效性、余额、模型配对、用量或价格。不得用下列结果估算模型表现或成本 |

## 两个应用怎样复跑

Windows、Python 3.12.0、uv 0.14.0、Git。按 [README 构建说明](../README.md#构建与测试) 完成 engine 环境。在同一个 PowerShell 会话执行，uv 需在 PATH。首次下载两个上游提交和依赖。脚本只接受新实验目录。每次运行都会写入临时测试数据。

```powershell
$lab = Join-Path $env:TEMP ('evalgate-apps-' + [guid]::NewGuid().ToString('N'))
engine\.venv\Scripts\python.exe deploy/targets/prepare.py $lab
if ($LASTEXITCODE) { throw '准备失败' }
engine\.venv\Scripts\python.exe deploy/targets/run.py $lab
if ($LASTEXITCODE) { throw '对照失败' }
```

[准备脚本](../deploy/targets/prepare.py) 只取两个已固定的仓库，各自使用独立虚拟环境。智扫通使用[本次 Windows 依赖快照](../deploy/targets/handoff-win.txt)，未安装不参与测试的 sentence-transformers。旅游助手用上游 backend/requirements.txt。项目原有 `tests/test_handoff_diagnosis_link.py` 10 通过、2 警告，`backend/tests/test_trip_graph.py` 94 通过、18 警告。仅运行这两个文件。

[运行器](../deploy/targets/run.py) 对每次执行用 git archive 解出指定提交，串行启动[应用侧驱动](../deploy/targets/target.py)。父进程不加载被测包，通过私有管道调用。应用侧使用环境变量白名单、独立 HOME 和临时库，关闭 Python 日志，禁止 Python socket 外连，Windows 事件循环所需的回环连接除外。这些措施用于可信测试代码的隔离，不提供任意代码沙箱。退出后回收临时源码和数据库。准备目录保留上游检出与虚拟环境供复跑。

[10 行原始结果](evidence/06-apps.jsonl) 包括提交、输入与夹具指纹、规则、预期、实际和耗时。除 durationMs 外，两次独立准备后的结果逐行一致。耗时包含解包和子进程冷启动。每种配置每轮一次，不能解释成模型重复采样。baseline、wrong-link 和行程标签表示同一应用提交下的受控实验条件，未比较两个真实发布版本。

### 智扫通

[695d69d](https://github.com/I-Eleanor/zhisaotong-agent/tree/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85) · FastAPI 0.128.0 · HTTPX 0.28.1。固定三轮文本，经诊断状态库 create/save 建立快照，再用 TestClient 调实际 POST /api/handoff。未执行诊断生成、检索、模型或公网请求。每次重放复用原用户、会话、诊断版本与消息键。父进程用 SQLite mode=ro 独立观察。首凭证仅在测试端内存使用，管道只传是否存在的标记。丢包时在 201 后丢弃响应，再确认库中已提交，不调用用户查询。

| 行 | 条件 | 核验 |
|---|---|---|
| 1、2 | 正常可见 / 提交后丢包 | 两组提交后与重放后均只新增 1 单，关联正确。重放 200，同单、幂等、无凭证。第 1 行用户查询可见，第 2 行未验证 |
| 3、4 | 重放响应已构造后，在临时工单库改错 diagnosis_id | 两组响应仍声称关联正确。独立断言 stored_diagnosis 预期 true、实际 false，均为 BUSINESS_FAIL |

同一故障钩子也对[原重放测试](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/tests/test_handoff_diagnosis_link.py#L310-L324)执行一次。正常和注入各通过一次。它检查返回值、凭证省略和总行数，未在重放后重读关联列。originalVisibleTest 仅来自可见组，丢包行共享该参照。**新增检出为一次受控关联损坏类型**，两个观察组不可算作两个真实缺陷。

### 旅游规划助手

[cdeb266](https://github.com/I-Eleanor/tourism_planning/tree/cdeb266687fedfa7c5c0860b66003826397bb408) · LangGraph 1.2.11。使用上游测试的两日草案、FakePlanner 与真实图，固定起始日 2026-12-28，不做模型修复。FakePlanner 替代地图、模型、最终组装和降级输出，图决定是否降级。分别检查原始草案的 TripFactValidator、图实际保留的景点数、独立实体规则。通过图时评估已接受的草案，降级时只分析输入草案，未声称已核验降级行程。

| 行 | 条件 | 原检查和工作流 | EvalGate |
|---|---|---|---|
| 5 | 四个不同 ID | 未拦截，2+2 | PASS |
| 6 | Harbour 和 Old Port 共用 poi-1 | 未检出，图接受 2+2 | BUSINESS_FAIL，预期空，实际 poi-1 在第 1、2 天 |
| 7 | 两个 Museum，ID 不同 | 原名称检查报重复，图去掉一个后因数量不足降级 | 原草案按 ID 通过。仅该条名称误报，降级仍需复核 |
| 8 | 同名同 ID | 名称检查检出，图去掉一个后降级 | 原草案重复，BUSINESS_FAIL |
| 9 | Exhibit 无 ID，能映射到两个实体 | 未拦截，图接受 | 第 2 天第 1 项证据不足，EXECUTION_ERROR |
| 10 | 模拟模型抛出 TimeoutError | 图触发降级 | TIMEOUT，EXECUTION_ERROR |

初次实验预期图会直接报跨天重复，实测不符。核对[结构解析器](https://github.com/I-Eleanor/tourism_planning/blob/cdeb266687fedfa7c5c0860b66003826397bb408/backend/app/utils/json_parser.py#L236-L247)发现按名称预先去重，所以图内事实校验报的是数量不足。将原始校验和图内结果分列，并为歧义组使用不同名称，避免被提前删除。四个可判定的原始草案中，按固定实体标注，原名称校验漏报 1、误报 1，独立规则两者均 0。第 6 行是实际校验器在模拟输入上的遗漏，不能据此声称真实模型已产生过该行程。

按 D15 人工核对，正常对照支持 PASS，新增关键关联错误和别名重复应 BLOCK，证据不足、超时或只拿到降级前输入时应 REVIEW。Java 的 verdict 仍为空，这里未验收自动门禁。

## Compose 与故障

本机 Windows 11 26100、Ryzen 7 7840H、Docker Desktop 4.64.0、WSL2 Linux amd64、Engine 29.2.1、Compose 5.1.0。Docker 可见 16 逻辑 CPU、16,341,196,800 字节内存。JDK 21.0.8 构建，容器 Java 21.0.13.1、Python 3.12.16、MySQL 8.4.13、RabbitMQ 4.4.2、nginx 1.30.9、Redis 8.12.2。镜像摘要见 [Compose](../deploy/compose.yaml)、[引擎镜像](../engine/Dockerfile) 和[实验覆盖文件](../deploy/bench.yaml)。首套运行中锁定当时的镜像，第二套从空卷按摘要复现。

按 README 构建三端，确保 Docker 空闲。在干净、独占的引擎项目运行以下命令。脚本会停启服务和写数据，禁止与其他请求混跑。第二套改用新项目名、四个新随机值和另一组回环端口，只做 smoke 和普通 queue_smoke。以下清理命令仅适用于刚创建的临时项目，复跑前先归档结果。

```powershell
$env:COMPOSE_PROJECT_NAME = 'eg06' + [guid]::NewGuid().ToString('N')
$env:JAVA_PORT = '28606'
$env:WEB_PORT = '28607'
$env:ENGINE_PORT = '28608'
foreach ($name in 'DB_PASSWORD','DB_ROOT_PASSWORD','MQ_PASSWORD','WORKER_TOKEN') {
    Set-Item "Env:$name" ([guid]::NewGuid().ToString('N'))
}
docker compose -f deploy/compose.yaml -f deploy/bench.yaml config -q
docker compose -f deploy/compose.yaml up -d --build
python deploy/smoke.py
npm.cmd --prefix web run demo
python deploy/benchmark.py
python deploy/queue_smoke.py --interrupt-broker --crash
# 仅本次独立环境，使用同一个项目名
docker compose -f deploy/compose.yaml -f deploy/bench.yaml down -v
```

- 第一套 28606/28607/28608、第二套 28616/28617/28618 的 Java、Web、FastAPI 均通过。第一套 Chrome 重放 202 → 200，同键同任务。三个任务分别为均通过、候选业务失败、候选两次超时算一次异常。第二套普通队列回归 2 批 4 项，2 通过、1 业务失败、1 执行异常，5 次回传。
- [故障记录](evidence/06-queue.txt) · [脚本](../deploy/queue_smoke.py)。停 RabbitMQ 后两批各积压 2 项，恢复后观察终态用时 18,985 和 33,235 ms。落盘后退出、回调已提交丢确认、执行刚开始退出，重启后分别 11,906、8,875、70,859 ms 观察到终态。计时从调用 start 前到轮询读到 FINISHED，含启动、退避、扫描和轮询，两个 MQ 任务依次观察。
- 三处中断各有 2 次有效回传，执行中断额外 1 次 EXPIRED。重复投递未增加有效结果，非法消息进死信 1 条，Worker 待回传 0。冲突和迟到另由 Java ApiTest 通过真实 MySQL 测试。
- 收尾按 eval_task.status、execution.state 与 COUNT(DISTINCT final_attempt_id)、attempt.status 和 outbox_event.status 分组核对。第一套 23 批 FINISHED，共 736 项，704 通过、5 业务失败、27 执行异常。736 个不同最终尝试，738 REPORTED、1 EXPIRED，739 SENT，主队列就绪及未确认均 0。含浏览器、预热、性能、限流和故障样本，不能当作业务通过率。无未解释丢失，无法推断外部副作用次数。

## 模拟性能和配额

[逐轮原始数据](evidence/06-bench.jsonl) · [驱动](../deploy/benchmark.py) · [实验 Worker](../deploy/bench_worker.py)。固定 probe-v1，两个相同行为版本 a/b，单场景，禁止重试。停止默认消费者，确认真实消费者数，独立卷，每实例并发 2、预取 2。单次 asyncio.sleep 200 ms，按 1、2、4 顺序，每组预热 16 项，随后 3 轮各 64 项。所有正式轮 576 项均通过。每轮取一次 docker stats 快照，仅统计实验 Worker，不能当成峰值或机器总量。

| Worker | 三轮有效执行/秒 | 排队 P50/P95 ms | 端到端 P50/P95 ms | Worker 合计 CPU 快照范围 | 合计内存 MiB |
|---|---|---|---|---|---|
| 1 | 7.90 / 8.19 / 8.21 | 4020 / 7371 | 4244 / 7594 | 5.44–6.19% | 55.26–55.50 |
| 2 | 15.38 / 16.31 / 15.39 | 2020 / 3699 | 2240 / 3923 | 11.17–15.78% | 110.56–110.84 |
| 4 | 27.87 / 26.27 / 25.71 | 1271 / 2193 | 1490 / 2414 | 21.85–28.99% | 221.17–222.15 |

每行 rows 依次为执行 ID、Worker、排队毫秒、端到端毫秒、引擎执行毫秒、终态、模拟请求事实。排队从 Java 创建任务到认领，端到端到最终回传处理写入的 finishedAt，均用服务端时钟，未计报告汇总和浏览器刷新。吞吐按 64 除以最晚完成秒数。延迟合并每组 192 项取最近秩。扣掉排队和引擎时间的剩余开销 P50/P95 分别为 18/26、19/29、20/26 ms，包含认领响应、SQLite、回传等，未单独测量纯 HTTP 回传。4 实例与 1 实例的吞吐中位数比约 3.21，主要观测到排队缩短。未定位瓶颈，不外推至真实模型或更大批次。

[模拟 HTTP 上游](../deploy/upstream.py)每组独立桶 5 次/秒、突发 3。4 实例各组总计 32 个请求。开启时用 [Redis Lua](../engine/evalgate/quota.py) 在请求前共享更保守的 4 次/秒、突发 2，留出网络抖动余量。用 Redis 时间检查每段连续授权的令牌上限，receivedUs 是上游收到请求的时间，可按秒重算请求曲线。

| 条件 | 429 数 | 等待 P50/P95 ms | 端到端 P95 ms |
|---|---|---|---|
| 关闭 | 25/32 | 0 / 0 | 1397 |
| 开启 | 0/32 | 767 / 6212 | 7828 |
| 暂停 Redis 后恢复 | 0/32 | 1513 / 8376 | 10343 |

第三组在提交前 pause，等待并发进入执行再保持 2 秒，期间完成数 0，观察到取令牌错误。调用 unpause 后 703 ms 首次观察到已完成项。429 在此探针记执行异常，以 facts.status 识别。限流降低拒绝数，同时增加等待。未验证 Redis 数据丢失、故障转移、公平性或真实账号配额。默认 Compose 不启用 Redis。

## 10｜双应用工作台

[可复跑实验与实际结果](APPS-10.md)替代 06 对最终交付的推断。原始记录按历史语义保留。双应用独立实验和普通 CI 分开，参见[验证](VALIDATION.md)。

## 11｜模型实验离线验证

仓库根目录用引擎虚拟环境执行 python -m pytest -q deploy/test_model.py 和 python deploy/check_model.py。前者验证计划、异常、重传和脱敏，后者复核本次完整归档的顺序、配置、平台指纹、追踪关系、断言和用量。CI 无模型凭证，无付费动作。实验栈准备与隔离见[实测](MODEL-11.md)。

## 12｜门禁回归

在 [09 独占栈](../README.md#受控-http-演示) 运行 python deploy/verify_gate.py。覆盖真实 HTTP 传输与本机独立服务、固定行程样本，以及受控过期组。脚本会停止并恢复 Worker、重启 server，要求没有其他任务在用该环境。标准输出为十份 API 报告，Chrome 通过 web/gate-demo.mjs 核对。另按原命令运行 queue_smoke.py --interrupt-broker --crash 验证恢复后的 BLOCK 和 REVIEW。CI 不启动应用实验、模型实验或压测。[矩阵与编号](GATE-12.md) · [本机验证](VALIDATION.md)

## 13｜受控 HTTP 故障与扩容

按[复验手册](OBSERVE-13.md)分别在两个全新独占项目运行 deploy/fault13.py 与 deploy/perf13.py。两者使用 09 实际 HTTP 客户端、独立服务、SQLite 实验写入和正式 Worker，不加载首轮 probe。python deploy/check13.py 离线复算[故障](evidence/13-fault.jsonl)与[性能](evidence/13-perf.jsonl)。CI 仅对这两份记录做复算和变异测试，另外继续运行固定样本、独立 HTTP、门禁矩阵和队列故障。
