# 08｜全面技术审计与验收基线

2026-12-28 · main · 首轮 `5f6c952` → 审计输入 `8fe50a4`。两者只差 9 份 Markdown。按 [PRD](PRD.md)、[第二轮验收](ROUND2.md)、[决策](DECISIONS.md)和[历史验收](ACCEPTANCE.md)核对。08 只改文档。

**结论：可复现的异步回归原型。** 最扎实的是任务一致性和独立业务断言。用户今天能在工作台观察预置差异，却无法据此决定一次真实模型或应用变更能否发布。保留调度与结果模型，优先补“实际运行了哪个版本、拿什么证明结果”这两个问题。若直接把当前 PASS 接入门禁，系统可能依据空证据作出建议。

## 1. 已经成立的能力

| 范围与状态 | 源码、测试和验证边界 |
|---|---|
| 目录与计划，已实现 | [Catalog](../server/src/main/java/io/evalgate/catalog/Catalog.java)校验项目归属，版本与套件追加发布。[TaskService](../server/src/main/java/io/evalgate/evaluation/TaskService.java)按项目与提交键查重，规范化摘要防同键异参，竞争失败退出事务再查。两角色 × 场景 × 重复数，250 行分批且同事务建发件箱。[ApiTest](../server/src/test/java/io/evalgate/evaluation/ApiTest.java)覆盖 12 路竞争、第二批后故障回滚、越权归属与重试。仅限项目数据归属，无用户权限系统。 |
| 可靠投递与接收，已实现限定路径 | [V1/V2](../server/src/main/resources/db/migration)以组合外键约束当前和最终尝试归属，事件按执行与代次唯一。项目一致性还依赖服务校验。[Outbox、Publisher](../server/src/main/java/io/evalgate/dispatch)短事务 SKIP LOCKED、事务外确认与退回、发送次数防旧确认。[Attempts](../server/src/main/java/io/evalgate/evaluation/Attempts.java)锁执行后查库时钟，45 秒租约，单次最多 180 秒，同尝试同内容幂等。Java 实测并发认领、过期、冲突、NEVER；[Python 测试](../engine/tests/test_worker.py)模拟丢确认、重启和隔离。 |
| 评测内核，已实现 | [core.py](../engine/evalgate/core.py)接收注入的适配器，区分业务失败、技术错误和通过，无断言不通过。[counter 测试](../engine/tests/test_core.py)证明可以换适配器。固定样本 16 条为 3 通过、7 业务失败、6 异常，见 [test_samples](../engine/tests/test_samples.py)。不衡量模型准确率。 |
| 工作台，部分实现 | [App](../web/src/App.tsx)、[Detail](../web/src/Detail.tsx)、[api](../web/src/api.ts)能载入样本、同键确认、追踪任务、按对查看最终与历史断言。运行中 [report](../server/src/main/java/io/evalgate/evaluation/TaskApi.java) 返回 409。[Queries](../server/src/main/java/io/evalgate/evaluation/Queries.java)按执行计数，缺失计入完成，按同任务、场景行和重复号配对。没有环境可比性校验。 |
| 独立实验，部分实现 | [驱动](../deploy/targets/run.py)用 git archive 和临时库，子进程通过管道交互，[测试端](../deploy/targets/target.py)限制网络，复用应用测试。直接调用 evaluate，编号 1–10 为本地序号，不能与 Java 执行编号关联。此次实际复跑，详见第 3 节。 |

## 2. 问题、严重程度与修复顺序

严重程度描述后果。高表示可能误判、重复操作或核心流程不可用，中表示影响排障、复现或规模。P0 须在所列能力投入使用前解决，P1 在对应验收前验证，P2 有测量依据再优化。下列事实来自代码和第 3 节实验，未来风险未当成已发生事故。

| 编号、程度、优先级 | 现状及源码依据 | 影响与最小改进 |
|---|---|---|
| A1 高 P0 · 09 | 通用接入缺失。[App.tsx L90/116](../web/src/App.tsx#L90)两次过滤 fixture。[Worker.run](../engine/evalgate/worker.py)对其他目标传空注册表。[samples](../engine/evalgate/samples.py)只有两个键，[行程](../engine/evalgate/adapters/trip_fixture.py)与[工单](../engine/evalgate/adapters/handoff_fixture.py)均按整个 Scenario 匹配。实测改场景名即两侧异常。 | 目录可登记不可执行的配置。将样本留作回归，独立实现一种受控 HTTP 契约与声明式断言，登记时校验能力，执行前再核对。UI 提供创建或导入和按来源筛选。专用核验留在适配层，禁止按项目名切换代码。 |
| A2 高 P0 · 09、11 | 版本可追溯性部分实现。Catalog.publish 哈希覆盖 targetRef 与 configSnapshot，claim 返回快照，Worker 构造场景时只传版本标签等字段，未用快照。[queue_smoke](../deploy/queue_smoke.py)三版使用同一配置，实测同指纹三种结果。[页面样本](../web/src/sample.ts)另把 label 放进快照，重载时未核对完整配置与套件内容。 | 仅凭指纹无法还原执行。明确区分显示名、实际执行配置和可比条件。冻结目标映射版本、适配器、数据、规则、工具条件和声明变量，校验目标返回的部署标识。换标签不应改变 HTTP 行为，换配置必须可观察，漂移不得默认为可比。fixture 的行为选择键要纳入记录。 |
| A3 高 P0 · 09、12 | 证据契约部分实现。[浏览器 Assertion](../contracts/browser.yaml)要求 rule、expected、actual、passed。[AttemptApi](../server/src/main/java/io/evalgate/evaluation/AttemptApi.java)用 Map，Attempts.report 检查布尔与总结果，未要求完整规则和来源。ApiTest.duplicateDeliveryLateResultAndLostResponse 直接调用服务，用仅含 passed=true 的断言和空 evidence 成功写入。 | 该测试验证幂等，顺带暴露业务校验空白。新路径先验证字段、规则覆盖、来源、版本与关联标识。异常允许部分证据，缺证不得形成可信通过。无效回调需可定位；旧记录不可自动补判。补跨语言正反例，不能靠生成浏览器类型证明内部契约。 |
| A4 高 P0 · 09、10、13 | 重放保障部分实现。Catalog.Scenario 接受用户指定 SAFE，Attempts.retry 在首轮超时或过租约时按该值重发。[delivery](../engine/evalgate/delivery.py)只保存已生成的结果。Worker 心跳与适配器并行，丢租约无法撤回已发操作。 | 外部写入后、SQLite 保存前退出仍可能二次建单或计费。目标能力与场景策略取更严格者，未知默认不重放。跨尝试保持同一业务操作键，独立重复隔离，无法核实先前写入则停下复核。验证响应丢失、过期与回调重传分别造成几次实际调用。 |
| A5 高 P0 · 09 | 对外访问控制缺失。现阶段符号引用不出站。[Json.snapshot](../server/src/main/java/io/evalgate/common/Json.java)限制 64 KiB、深度与部分字段名，不能判断任意文本是否含秘密。公开目录可读快照，内部共享令牌，Compose 端口绑回环。 | 保持隔离部署。服务端受控清单解析地址与凭证引用，独立目标客户端，不转发 Java 认证头。限制目的地、方法、路径、重定向、超时及收发体积。按字段白名单记录，合成标记检查浏览器、库、日志、队列和暂存。无需先建复杂权限系统。 |
| A6 高 P0 · 10 | 应用接入部分实现。[工单核验](../engine/evalgate/adapters/zhisaotong.py)先读首次提交再重放，隔离 Observer 将读到的行标为 visible=True，证明只读端可见。原可见重放单例的结果还被复用于丢包组。 | 分组保留真实路由、独立观测和清理证据，首次可见才验证用户查询。原测试与平台用相同输入对照，单独标明无原对照的组，不能将共享参照计作两次独立检出。 |
| A7 高 P0 · 10 | 最终行程核验部分实现。target.py 在 fallback 时返回原 draft。[实体规则](../engine/evalgate/adapters/tourism.py)只看传入计划，对来源无感知。归档第 7 行即使最终图数量为 2+1，仍给草案 PASS。 | 业务报告分开记录草案、降级和最终交付。以最终输出独立映射实体，无法唯一映射或拿不到最终结果则证据不足。保留图状态和工具条件，避免把草案分数用于放行。 |
| A8 高 P0 · 11 | 模型对照缺失，真实效果与费用未验证。Result.usage 固定 None，AttemptApi.Result 用 @Null，report 只写耗时等字段。V1 预留 token 和费用列，Detail 固定显示未知。 | 先通用量契约、预算停止与调用对账，再运行获授权模型。按 Execution 算效果，按实际调用去重算资源，包括已计费失败。无账单依据显示未知。 |
| A9 高 P0 · 12 | 自动建议缺失。Attempts.reconcile 只写 FINISHED 或 TIMED_OUT。verdict、reasons 为空。[demo](../web/demo.mjs)还断言未计算。Detail.difference 只看两侧状态，无法区分两边失败的是哪条规则。 | Java 对冻结策略和最终证据计算、持久化原因与引用，终态和建议保持一致。同步协议、页面及 CI 断言。两侧都失败时展示规则变化，按预先定义的严重性粒度判定。 |
| A10 中 P1 · 13 | 恢复部分实现。Journal.deliver 耗尽会标 REVIEW 并拒绝消息，recover 仅启动时扫 PENDING。认领前失败可能死信，任务截止后才记缺失。鉴权失败 Worker 以 0 退出，Compose on-failure 不会拉起。[FastAPI](../engine/evalgate/api.py)独立进程只返 UP，Java 关闭 Rabbit 健康项。 | 监测消费者、积压年龄、死信与 REVIEW，记录人工对账办法。注入故障核对恢复时间，别把三个 HTTP 200 当作消费能力。若独立健康容器继续无业务职责，可移出默认部署。 |
| A11 中 P1 · 13、14 | 容量未验证。[bench_worker](../deploy/bench_worker.py)替换注册表，扩容组只 sleep 200 ms，配额组才请求模拟上游。发布每批最多 32 条逐条等确认，reconcile 一次读全部到期 ID，[前端 list](../web/src/api.ts)遍历所有页。 | 先测真实 HTTP 端到端和大报告资源，分开报告排队、执行与收尾。500 场景、1 万执行是保护上限。P2 按瓶颈决定扫描分批、游标展示或发送改造，不据此拆服务。 |
| A12 中 P1 · 14 | 独立交付部分实现。[Compose](../deploy/compose.yaml)固定镜像摘要，挂载本机构建 JAR 和 dist。[CI](../.github/workflows/ci.yml)实际构建、运行浏览器和队列故障，但双应用和性能只跑 [verify_06](../deploy/verify_06.py)，不复跑驱动或压测。 | 区分无旧仓库的默认回归、具备依赖的应用实验、授权模型实验。验证空库及 V2 已有记录升级，旧报告保持原意，附环境、回退和清理步骤。 |

## 3. 运行记录与复现

Windows，JDK 21.0.8、Python 3.12.0、Node 24.13.0、Docker Server 29.10.2。复用已安装依赖与运行中的引擎。普通沙箱首次访问 Docker、GitHub 被拒，授权后复查成功。按 [README](../README.md) 准备依赖及临时凭证，命令从仓库根目录执行。

| 验证 | 本次执行与结果 |
|---|---|
| Git 与 CI | `git diff --name-only 5f6c952 8fe50a4`、`git ls-remote origin refs/heads/main`、`gh run list --limit 3`。输入与远端一致，[规划 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52214845143)和[首轮 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52127960602) 成功。 |
| 本机回归 | server 下 `.\mvnw.cmd -B -ntp clean verify` 使用临时 MySQL，12 通过 0 跳过，JAR 成功。根目录 `engine/.venv/Scripts/python.exe -m pytest engine -q` 50 通过，`npm.cmd --prefix web test` 11 通过，`npm.cmd --prefix web run build` 成功。本机未重新生成 OpenAPI 类型。 |
| 独立实验 | `python deploy/verify_06.py` 复算归档通过。另按[环境准备](SYSTEM_TESTS.md#两个应用怎样复跑)复用已有隔离依赖，以 `$lab` 指向两个实验检出目录的父目录，实际执行下方比对。10 条仅耗时允许不同，输出 `10 True`。未改两个应用。 |
| 主链路 | 随机独占项目和凭证，Java、Engine、Web 端口 28861、28862、28863。Compose 配置与启动成功，三个 HTTP 检查通过，先 API 四批再 Chrome 三批，合计 14 个执行、16 次尝试。最后 down 清理，按项目标签查容器、卷无残留。 |
| 未重跑 | 原应用完整测试、进程故障和扩容压测沿用 [06](SYSTEM_TESTS.md)。[故障记录](evidence/06-queue.txt)中执行中退出出现一次 EXPIRED。归档复算吞吐中位数 8.19/15.39/26.27 项每秒，模拟 429 从 25/32 到 0/32，只能说明该实验。无模型调用、真实费用、线上缺陷或生产容量结论。 |

### 双应用证据

```powershell
engine/.venv/Scripts/python.exe deploy/targets/run.py $lab | python -c "import json,sys; read=lambda lines:[{k:v for k,v in json.loads(l).items() if k!='durationMs'} for l in lines]; a=read(sys.stdin); b=read(open('docs/evidence/06-apps.jsonl',encoding='utf8')); print(len(a),a==b); assert a==b"
```

[06-apps.jsonl](evidence/06-apps.jsonl) 顺序固定。智扫通 695d69d 第 1–4 行，合成三轮诊断状态，实际 TestClient 工单路由与临时 SQLite。可见和丢包各一条通过，首次写入后丢弃响应，重放省略凭证，丢包组用户查询未验证。另两条在重放响应生成后注入关联损坏，原可见测试通过，独立读库 stored_diagnosis 失败。只算一种注入。旅游助手 cdeb266 第 5–10 行，真实图配 FakePlanner、固定日期和地图。基线通过，别名被图接受后检出 poi-1 跨天重复，同名异 ID 和同名同 ID 仅草案分别通过和失败，歧义及超时为执行异常。合计 4/4/2。每应用各一个提交，不能声称比较过两版真实发布。

### 主链路反例

以下为当时的 PowerShell 探针。仅在 [README](../README.md) 所述全新独占项目运行，先设置四个随机凭证和空闲端口。失败时停止后续测试，核准本次项目名再清理。

```powershell
$env:COMPOSE_PROJECT_NAME='eg08'+[guid]::NewGuid().ToString('N')
docker compose -f deploy/compose.yaml config -q
docker compose -f deploy/compose.yaml up -d --build
python deploy/smoke.py
@'
from deploy.queue_smoke import api
import time
p='/projects/'+api('/projects',dict(code='audit08',name='Audit',adapterKey='tourism'))['id']
v=[api(p+'/versions',dict(label=l,targetRef=t,configSnapshot={'commit':'fixture-v1'}))['id'] for l,t in [('baseline','fixture'),('alias','fixture'),('timeout','fixture'),('external','audit-http')]]
print([(x['label'],x['fingerprint']) for x in api(p+'/versions')['items']])
def suite(k):
 c=dict(caseKey=k,severity='CRITICAL',fixtureRef='map-v1',replayPolicy='SAFE',input={'days':2,'candidates':['poi-1','poi-2','poi-3']},expected={'days':2,'duplicates':[]})
 return api(p+'/suites',dict(suiteKey=k,revision=1,rulesVersion='r1',cases=[c]))['id']
s=suite('two-days')
tasks=[api(p+'/tasks',dict(baselineId=v[0],candidateId=v[i],suiteVersionId=j,repetitions=1))['taskId'] for i,j in [(1,s),(2,s),(3,s),(1,suite('renamed'))]]
for t in tasks:
 path='/tasks/'+t
 for _ in range(90):
  if api(path)['status']=='FINISHED':break
  time.sleep(1)
 r=api(path+'/report')
 print(t,r['task']['traceId'],r['task']['verdict'],r['pairs']['items'])
 for e in api(path+'/executions')['items']:
  h=api('/executions/'+e['executionId']+'/attempts')['items']
  print(e['executionId'],e['finalAttemptId'],[(a['attemptId'],a['errorCode'],[x for x in a['assertions'] if not x['passed']]) for a in h])
'@ | python -
npm.cmd --prefix web run demo
docker compose -f deploy/compose.yaml down -v --rmi local
```

三种 fixture 版本均返回 `86c46a8376e0e4ddc5787cf1e8d3e10197eb366ba5ca35655e46dbb8193f00d3`。这是哈希输入相同导致的。四批均 FINISHED、verdict=null。以下编号仅对应本次临时库。

| 任务 | 观察 |
|---|---|
| 1 | traceId `4467e865cea344ceb097a85a8511523b`，two-days 第 1 次。执行 1 → 尝试 1 PASS，执行 2 → 最终尝试 2 BUSINESS_FAIL。cross_day_duplicates 期望 []，实际 poi-1 在第 1、2 天。报告将 1 与 2 配对。 |
| 2 | traceId `0336ac439661441aa99ea196c15f1956`，基线执行 3 PASS。候选执行 4 → 尝试 4 TIMEOUT → 新代次尝试 9 TIMEOUT → finalAttemptId=9。报告为 PASS 对 EXECUTION_ERROR，分母 2。尝试号不连续，关联须看外键。 |
| 3 | 已知 tourism 适配器，候选 targetRef=audit-http 可登记并提交，执行 6 报 UNKNOWN_ADAPTER。代码在查注册表时就失败，未验证真实 HTTP。 |
| 4 | 新套件沿用输入、预期、规则和夹具，场景键改 renamed，执行 7、8 都报 UNSUPPORTED_SCENARIO。 |
| 5–7 | Chrome 同键重放 202 → 200，reordered 双通过，alias 新增失败，timeout 两次尝试 15/16 后无法比较，终态轮询停止。页面门禁未计算、费用未知。 |

追踪入口为 POST /projects/{id}/tasks → 同事务 execution 和 outbox_event → RabbitMQ 定位消息 → claim 绑定 current_attempt_id → evaluate → SQLite → PUT result → Java 事务更新 final_attempt_id 或新代次 → 扫描收尾 → GET /tasks/{id}/report。上表编号来自公开 API，内部步骤按源码和测试还原，未抓取该次全部消息或 SQL。历史 [07 报告](evidence/07-reports.jsonl)另有 4 批、10 执行、11 尝试，任务 3 的执行 6 对应尝试 6、7。旧号不能与新库联查。

## 4. 冻结后续验收基线

[路线](ROADMAP.md)的顺序够用，验收细节还需补强。09 必须先让实际执行版本、证据和安全重放可核对，10 要固定最终结果来源，11 在发起调用前解决预算和记录，12 才有可靠输入。保留 D01–D16，不增加阶段。以下是后续验收要求与审计建议，未在 08 实现。

| 会话 | 最低可验收范围和失败条件 |
|---|---|
| 09 | 无旧仓库时，从工作台登记两个受控版本、导入或创建场景，独立第三服务留下与报告关联的收件证据。建议冻结无关样例为单位换算，100 cm → 1 m，候选错误返回 10 m，另设正确候选与超时，分别得到双通过、新增业务失败、执行异常。换同契约目标仅改配置。未授权地址、重定向、超限、凭证标记、版本不符、证据缺项、不可安全重放均有负例，核对目标实际收件数。保留原三组 Chrome 和 16 条离线回归，明确来源。 |
| 10 | 沿用第 3 节十条条件，真实测试服务经 UI → MQ → Worker → 目标 → 回调 → 报告。每组记录任务、追踪、目标提交、请求、独立观测和清理。工单可见与丢包均核对新增一单、原诊断、重放无凭证，缺读权限不得通过。行程另取最终交付物核验别名、同名异 ID、歧义、降级与超时。与原检查同输入列检出、漏报和误报，不要求制造新增缺陷。 |
| 11 | 至少一个目标两种获授权真实配置。按 [验证设计](VALIDATION.md)预先封存独立留出集及摘要、唯一变量、工具响应、重复数、顺序、预算与停止条件。开发反例不充当留出集。建议每场景每侧 3 次，预算不足在运行前明确调整，未获授权或预算不足以完成配对则受阻。主指标为业务通过数 / 该侧计划执行数，列配对改善、退化、不变及不可比，保留逐次时延、波动、调用量和可核实费用。模拟工具、真实模型、固定样本分列。 |
| 12 | 冻结策略版本与变更范围，按场景和重复号配对，仅采最终有效结果。下表逐例验证持久化、API、页面同值，重启、重复和迟到回调不改变结论。旧数据缺依据保留未计算。 |
| 13 | 对 09 的 HTTP 路径注入 MQ 中断、执行中退出、写后丢响应、回调丢确认、旧结果迟到、限流不可用。按 trace 串起任务、消息、尝试、收件和回调。检查重复生效与未解释丢失均为 0，未决项可对账，敏感标记无泄漏。固定机器、输入、配额和延迟，1/2/4 实例各至少三轮，保留原始数据、排队、端到端 P95、吞吐、异常率、资源与恢复时间，不设虚构提速目标。 |
| 14 | 干净检出分步验证默认部署、第三服务、两个应用及模型证据与门禁。附版本、命令、期望、实测、证据、限制、升级清理和贡献。缺项明确未通过。 |

### 门禁判定样本

基于 [07 记录](evidence/07-reports.jsonl)重建有完整来源的样本，不回填历史。下表是预期，当前系统均未自动判定。

| 条件 | 预期 |
|---|---|
| 运行中 | 不出建议，报告 409 |
| 可比关键项 PASS → BUSINESS_FAIL，另有一对超时或缺失 | BLOCK，同时保留异常原因。阻断依据须来自可比的一对 |
| 无上述阻断，存在缺失、最终超时、未声明环境变化、关键失败持续、证据不足或外部副作用不明 | REVIEW。仅不可比的一对出现状态差异不能断言退化 |
| 完整可比，关键项均通过，另有 NORMAL 新增失败 | PASS，非关键差异仍展示 |
| 关键基线失败、候选修复，其他条件满足 | 按候选无遗留关键失败处理，列明改善 |
| 仅有 NORMAL，如 07 任务 4 | v0.2 未明确空关键集合。建议默认 REVIEW，在 12 写入策略并测试，避免无覆盖时误报关键通过 |

## 5. 业务价值与技术追问

现有增量是从回复外部核验业务事实，能揭示原检查遗漏。只看预设成功率、健康页或固定延迟吞吐，无法回答改提示词后是否退化。对单应用少量用例，直接跑已有测试更省维护；平台要靠跨目标复用、可比证据和自动建议证明额外部署成本值得。暂不引入通用脚本执行、模型裁判、新微服务或常驻 Redis。

| 方向 | 现在能解释的内容 | 追问时必须交代的限制 |
|---|---|---|
| AI 应用 | 用实体与业务事实评价结果 | 还没有模型留出集、真实调用和波动结论 |
| Agent | 多轮重放、工具副作用、图降级 | 诊断状态由驱动合成，图使用 FakePlanner，未证明真实工具选择质量 |
| Python 后端 | asyncio 并发、取消、暂存和重传 | FastAPI 仅健康检查，暂无通用应用出站链路 |
| Java 后端 | 唯一键、事务发件箱、租约和最终尝试 | 回调去重无法约束外部系统，缺少完整证据校验和决策持久化 |
| 测试开发 | 受控破坏、反例、同键重放和故障恢复 | 需同输入参照、误报与漏报数据，不能声称线上收益 |

[学习与口述练习](learning/08-audit.md) · [下阶段交接](HANDOFF.md)
