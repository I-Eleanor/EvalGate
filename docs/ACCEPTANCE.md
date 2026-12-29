# 07｜EvalGate 项目验收

2026-12-27 · [应用代码基线 7abdaf9](https://github.com/I-Eleanor/EvalGate/tree/7abdaf940f83684da5b4ac7d4303eb6d3c56980a) · [需求原文](PRD.md) · [演示讲稿与面试](learning/07-interview.md)

**会话 07 的交付完成，PRD v0.1 部分满足。** 已复现固定样本从提交到证据的流程，以及两个实际应用的隔离业务路径。流程在版本对比处结束。**系统没有给出发布建议**，不具备自动放行能力。真实模型、用量、费用与生产效果没有验证。

## 三分钟演示

先看[任务 2 的报告](evidence/07-report.png)。同一批次已经完成 2/2，候选通过数却是 0/1。点「查看证据」，比较下图候选与基线的最后一条规则。两天都有景点，第二天换了名字，仍然去了同一个地方。

![固定样本的报告详情。基线无重复，候选的 poi-1 在第 1 天和第 2 天重复](evidence/07-alias.png)

再看[任务 3 的两次超时](evidence/07-timeout.png)。没有取得行程，无法判断是否重复。最后打开[实际应用记录](evidence/06-apps.jsonl)第 6 行，核对真实工作流是否接受了同类草案。网页只跑内存样本，应用实验通过独立 Python 入口完成，两条路径的地图、样本和执行编号各自独立。

### 本次实际操作

按 [README 的构建与演示步骤](../README.md#浏览器固定样本演示)，使用全新 Compose 项目、回环端口 Java 28706、Web 28707、FastAPI 28708。Chrome 158 无头运行，连接 nginx、Java、MySQL、RabbitMQ 和单个 Python Worker。固定项目 `eg-trip-v1`，版本快照 `fixture-v1`，基线 `baseline`，场景 `two-days`，地图 `map-v1`，规则 `r1`，策略 `SAFE`。前三批用 `itinerary` v1。编号仅对应这次空库。

| 任务和候选 | 计划 | 通过 / 业务失败 / 执行异常 / 缺失 | 看到的事实 | 人工按 D15 解读 |
|---|---:|---|---|---|
| 1 · reordered | 2 | 2 / 0 / 0 / 0 | 交换日期，均通过。首次 POST 后丢弃响应，刷新同键确认 202 → 200，仍为同一任务 | 本组完整可比，支持 PASS |
| 2 · alias | 2 | 1 / 1 / 0 / 0 | 基线尝试 #3 通过，候选 #4 的 `cross_day_duplicates` 预期 []，实际 poi-1 在第 1、2 天 | 新增关键失败，BLOCK |
| 3 · timeout | 2 | 1 / 0 / 1 / 0 | 候选执行 #6，尝试 #6 和 #7 都是 TIMEOUT，最终只取 #7 | 证据不足，REVIEW |
| 4 · alias | 4 | 2 / 2 / 0 / 0 | 单独登记 `normal` v1，严重性 NORMAL，重复 2 次。页面显示两条新增失败，重复序号 1、2，均无关键标记 | 保留非关键差异。此批没有关键场景，不能据此断言关键规则已通过 |

[前三批 Chrome 输出](evidence/07-chrome.txt) · [四批 API 摘录](evidence/07-reports.jsonl)。每行合并同一任务的 report、executions、attempts，保留任务摘要、配对、执行和尝试的选定字段。4 批共 10 个执行、11 次尝试、10 个不同最终尝试。所有 `verdict`、`reasons`、`cost` 均为 null。界面显示门禁未计算、费用未知。耗时 0 ms 由内存样本按毫秒向下取整产生。

## 对照 PRD 逐项验收

### 使用者、范围与最短流程

| 需求 | 结论与证据 |
|---|---|
| 自有测试环境，版本化场景和受控适配器 | **已验证限定范围。** [目录、快照与并发测试](../server/src/test/java/io/evalgate/evaluation/ApiTest.java)覆盖版本归属、场景重复回滚和计划校验。[第三种 counter 适配器](../engine/tests/test_core.py)仅验证引擎扩展。[Worker](../engine/evalgate/worker.py)只解析固定目标。工作台可载入样本和选择目录，场景维护用 API。没有验证任意第三个应用全链路。 |
| 选择项目、基线、候选和用例集，同批执行 | **通过固定样本验收。** [浏览器脚本](../web/demo.mjs)拒绝同版提交，验证重放及三组终态。[任务拆分](../server/src/main/java/io/evalgate/evaluation/TaskService.java)按两个角色、用例和重复号生成独立执行。 |
| 对照事实和耗时，显示差异、证据和非关键项 | **已验证单次尝试和状态差异。** [页面](../web/src/Detail.tsx)标识最终尝试，展示两侧耗时、断言与事实。任务 4 验证非关键项。没有自动汇总版本耗时变化或推断环境可比性。 |
| 给出发布建议，不部署生产 | **建议未实现。** [汇总逻辑](../server/src/main/java/io/evalgate/evaluation/Attempts.java)只写 FINISHED 或 TIMED_OUT。CI 跑隔离测试，未触发生产发布。 |
| 排除通用代码审查、任意仓库执行、模型网关和大型权限系统 | **符合范围。** [应用运行器](../deploy/targets/run.py)只对固定提交运行可信测试驱动。无通用沙箱、生产访问控制或公网部署验收。 |

### A · 智扫通

[695d69d 实验条件](SYSTEM_TESTS.md#智扫通) · [逐行记录](evidence/06-apps.jsonl) · [独立断言](../engine/evalgate/adapters/zhisaotong.py)

| 需求 | 结论与证据 |
|---|---|
| 多轮后转人工，首次响应可见 | **隔离路径通过。** 固定三轮状态，真实工单路由和临时 SQLite。第 1 行首次 201，重放 200，同一工单，只新增 1 单且关联原诊断。首次凭证可查。未跑诊断生成或检索。 |
| 首次提交后丢包，同请求重放 | **隔离路径通过。** 第 2 行在 201 后丢弃响应，先以只读连接观察首次写入，再复用用户、会话和消息键。重放后仍只新增 1 单，关联正确。`userQuery=unverified`，无法证明用户能查。 |
| 重放省略 access_key，不保存访问凭证 | **检查范围内通过。** 第 1–4 行 `credential_omitted=true`。[驱动](../deploy/targets/target.py)只传存在标志，凭证仅在测试端内存使用。[替身测试](../engine/tests/test_handoff.py)覆盖返回空字段、泄露和日志标记。未审计外部生产日志。 |
| 未落库、重复建单或关联错误应失败 | **分层验证。** 无写入和重复写由替身测试覆盖。成功读到零单判业务失败，读库中断判执行异常。第 3、4 行在真实路由构造重放响应后人为改错临时库关联，`stored_diagnosis` 期望 true、实际 false。 |
| 相对原检查新增检出 | **受控对照成立。** 原可见组重放测试在同一注入下仍通过，独立读库检出。两组共享一个原测试参照，只计算一种受控破坏，不能声称发现两个线上缺陷。 |

### B · 旅游规划助手

[cdeb266 实验条件](SYSTEM_TESTS.md#旅游规划助手) · [逐行记录](evidence/06-apps.jsonl) · [实体规则](../engine/evalgate/adapters/tourism.py)

| 需求 | 结论与证据 |
|---|---|
| 固定两天、候选和模拟地图，基线无重复 | **隔离路径通过。** 第 5 行实际 LangGraph 接受 2+2 个景点，四个 ID 不同。规划器、地图和模型输出受控。 |
| 格式正确仍重复，指出日期和实体 | **检出原检查遗漏。** 第 6 行 Harbour 和 Old Port 共用 poi-1。原名称校验未拦截，工作流接受草案，独立规则定位第 1、2 天。没有证据表明真实模型生成过此行程。 |
| 防止把同名当作同一实体 | **对照已验证。** 第 7、8 行分别是同名异 ID 和同名同 ID，独立规则对原草案分别通过、失败。两次图均降级，`source=draft` 只覆盖降级前草案，最终输出待复核。 |
| 不完整结果不能算成功 | **通过。** 第 9 行第 2 天第 1 项无法唯一映射，报 INSUFFICIENT_EVIDENCE。第 10 行模拟超时，报 TIMEOUT。两者均为执行异常。 |

两套应用各固定一个真实提交，在同一提交上改变受控条件。07 重跑 10 条，4 条通过、4 条业务失败、2 条执行异常，除 `durationMs` 外逐行与 06 相同。原相关测试文件的 10 和 94 项通过来自 06，07 只随运行器再次执行智扫通原重放单例及旅游助手校验和工作流对照。

### 放行条件与追溯

| 条件 | 验收边界 |
|---|---|
| 新增关键失败优先阻断 | **仅人工判读。** 任务 2 支持 BLOCK。按 [D15](VALIDATION.md#对照与门禁)，同批另有缺失仍应阻断并列明缺失。这是规则推演，未运行混合批自动判定。 |
| 异常、缺失、环境不一致、未完成、遗留关键失败需复核 | **部分验证。** 任务 3 无法比较。[ApiTest](../server/src/test/java/io/evalgate/evaluation/ApiTest.java) 验证运行中报告 409、超时收尾 1 通过 1 缺失、NEVER 过期 2 缺失。[页面测试](../web/src/App.test.tsx)覆盖缺失和持续失败。环境一致性和 REVIEW 需人工检查。 |
| 样本齐全、可比且关键规则通过才可建议通过 | **人工条件，未自动执行。** 任务 1 满足该样本范围。任务 2、3 同为 FINISHED，也都不能放行。 |
| 保留计划总数、分类和未知成本 | **展示通过。** [查询](../server/src/main/java/io/evalgate/evaluation/Queries.java)按执行计数，按场景与重复号配对。总数保留，完成数包含缺失。重试只增加尝试。费用未知，未验收用量采集、定价或计费去重。 |
| 从结论追到版本、场景、预期、实际、脱敏证据及复现 | **在上述路径通过。** 例如任务 2 → 版本 1/3 → two-days 第 1 次 → 候选执行 #4 → 最终尝试 #4 → 断言和 visits。应用侧用 commit、caseKey、version、指纹和 facts 独立定位。 |
| 真实模型版本、配置、重复与波动 | **未验证。** 无已确认预算，未发起模型调用。固定样本重复、两次环境复现和模型采样含义不同。 |

## 复验方法与数据来源

- Windows，JDK 21.0.8、Python 3.12.0、uv 0.14.0、Node 24.13.0、Docker Engine 29.2.1。三端构建和命令见[进度](PROGRESS.md)。重新验证 Java 12、Python 50、Web 11 项及 OpenAPI 类型一致性。
- 在根目录运行 `python deploy/verify_06.py` 核对应用归档和性能统计。按[双应用复跑步骤](SYSTEM_TESTS.md#两个应用怎样复跑)可从空目录准备。07 复用 06 已准备的两个独立依赖环境，每次执行重新解出固定提交并创建临时库。对照方法为逐行解析 JSON，仅移除顶层 `durationMs` 后按原顺序比较全部字段。
- [队列故障](evidence/06-queue.txt)与[性能数据](evidence/06-bench.jsonl)来自 06。07 本机没有再做进程中断或扩容压测。固定等待 200 ms，1/2/4 Worker 吞吐中位数 8.19/15.39/26.27 项每秒。模拟配额下 429 从 25/32 降至 0/32，端到端 P95 从 1397 升至 7828 ms。仅说明该单机实验中的取舍。
- 复现任务 4 时，在全新隔离环境跑完 `npm.cmd --prefix web run demo` 后、关闭 Compose 前，从根目录使用相同 JAVA_PORT 执行以下 PowerShell 片段一次。在工作台打开返回的任务编号，检查两行差异。只向本次样本项目登记用例及任务。

```powershell
@'
from deploy.queue_smoke import api
p = "/projects/" + next(x["id"] for x in api("/projects")["items"] if x["code"]=="eg-trip-v1")
v = {x["label"]: x["id"] for x in api(p+"/versions")["items"]}
case = dict(caseKey="two-days", severity="NORMAL", fixtureRef="map-v1", replayPolicy="SAFE",
            input={"days":2,"candidates":["poi-1","poi-2","poi-3"]},
            expected={"days":2,"duplicates":[]})
s = api(p+"/suites",dict(suiteKey="normal",revision=1,rulesVersion="r1",cases=[case]))
t = api(p+"/tasks",dict(baselineId=v["baseline"],candidateId=v["alias"],
                       suiteVersionId=s["id"],repetitions=2))
print(t["taskId"])
'@ | python -
```

本页为 07 原始验收。第二轮 09 的独立服务与证据校验另见[HTTP 实测](HTTP-09.md)，不改变历史结论。

## 第二轮补充｜10

[双应用验收](APPS-10.md)补上 A6、A7 的在线路径和最终交付证据。首轮描述保留当时范围。模型、门禁、正式性能和整体验收仍待后续阶段。

## 第二轮补充｜11

[同一 Flash 两种提示配置](MODEL-11.md)的 12 对真实调用已逐条核对，全部不变。费用只有按公开价估算。独立合成分流目标，不代表智扫通或行程助手的真实模型验收。

## 第二轮补充｜12–13

[自动门禁](GATE-12.md)已保存规则级证据和建议，历史 v1 不回填。[受控 HTTP 复验](OBSERVE-13.md)将真实传输、模拟上游、共享配额和外部写入分开核对。两者不触发部署。[会话 14 逐项验收](DELIVERY-14.md)与[复现手册](REPRODUCE-14.md)记录 v0.2 交付结果，以上为历史结论。
