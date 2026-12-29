# 14｜EvalGate v0.2 端到端验收

2026-12-29 · [运行代码 4801487](https://github.com/I-Eleanor/EvalGate/tree/4801487) · [复现、升级与清理](REPRODUCE-14.md) · [原始证据](evidence/14) · [贡献与五方向口述](learning/14-delivery.md)

**第二轮限定范围内通过。** 从空库启动，不提供工单或行程仓库也能完成单位换算服务的登记、执行、对比和建议。两个原应用另在专用栈运行。外部 HTTP 每个执行最多主动发送一次，副作用不明时须核对。平台只给建议，不触发发布。未获得模型改善或生产容量证据。

## 三分钟演示

1. **30 秒，先看分母。** 打开下图和[门禁记录第 1 行](evidence/14/gate.jsonl)。计划四项，2 通过、1 业务失败、1 执行异常。完成 4/4 只说明收尾完成。
2. **60 秒，解释阻断。** 从 length 第一次进入候选执行 2、最终尝试 4。预期 1 m，错误版本返回 10 m。基线执行 1、尝试 1 通过。另一对 delayed 候选执行 4、尝试 3 超时，无法比较。新增关键失败足以阻断，超时另列。查看同配置的[独立 HTTP 收件与实值](evidence/14/http.jsonl)时按该栈的任务 2 查，两个栈的编号互不关联。
3. **45 秒，证明没有重复计数。** [默认栈任务 3](evidence/14/trace.jsonl)的执行 6 经消息 8 和 10 产生尝试 6、7，只有 7 是最终结果。两次 TIMEOUT 计一项异常。HTTP 用 NEVER，不沿用固定样本重试。
4. **45 秒，回到应用。** 打开[双应用任务 2、9](evidence/14/apps.jsonl)。工单响应丢失后读库仍可见一单，用户查询未验证。行程中 Harbour 和 Old Port 同为 poi-1。对照[真实模型实验](MODEL-11.md)，四个独立场景上没有观察到改善。

![Chrome 门禁栈任务 1，已完成四项，关键退化和超时同时保留](evidence/14/mixed.png)

## 按需求核验

对照 [PRD](PRD.md)、[第二轮](ROUND2.md)、[路线图](ROADMAP.md)、[审计第 2、4 节](AUDIT-08.md)。下表的版本是能力交付点。14 在同一干净检出 4801487 实跑，另列历史归档复算。完整指令、工具版本、前置条件和独占栈分组见[复现手册](REPRODUCE-14.md)。验收脚本和文档在本次交付提交中，应用、迁移、接口及部署镜像未改。

| 版本与要求 | 预期和关键命令 | 实得与证据 | 边界 |
|---|---|---|---|
| 08 · 1715a26 · 冻结对照 | `git diff --name-only 5f6c952 1715a26`，查清缺口并能从任务追到尝试 | 差异仅 11 份 Markdown。[旧反例](AUDIT-08.md)与[新两代尝试](evidence/14/trace.jsonl)均可定位 | 旧探针只读历史，09 起限制登记 |
| 14 · A12 · 独立启动 | `git clone --no-local`，三端构建、`config -q`、`up -d --build`、`smoke.py`，空库应能工作 | [构建](evidence/14/build.txt) Java 17、Python 75、部署 29+4、Web 12 全过。JAR、镜像、dist 成功，类型无漂移。默认 6 服务，HTTP 8 服务，[挂载核查](evidence/14/stacks.jsonl)没有外部仓库 | 本机工具和依赖缓存可用，未在全新物理机冷下载 |
| 首轮 · 5f6c952 · 计划与历史回归 | `mvnw.cmd -B -ntp verify`、`python -m evalgate.samples`、`npm.cmd --prefix web run demo` | [Java 测试](../server/src/test/java/io/evalgate/evaluation/ApiTest.java)含同键竞争、事务回滚、冲突、过期。16 条中 3 通过、7 业务失败、6 异常。[Chrome](evidence/14/chrome.txt)同键确认 202 → 200，调序 PASS、别名 BLOCK、超时 REVIEW | 内存替身，费用未知。固定样本不能评估线上准确率 |
| 首轮 · 04–06 · 故障与独立驱动 | `queue_smoke.py --interrupt-broker --crash` 能恢复，`targets/run.py` 复现历史十条 | [队列](evidence/14/queue.txt)两批恢复，三处中断各 2 REPORTED，执行中另 1 EXPIRED。死信 1，暂存空。独立驱动 4 通过、4 业务失败、2 异常，去掉 durationMs 与[06 明细](evidence/06-apps.jsonl)逐条相同 | 固定样本 SAFE。06 模拟压测仅 `verify_06.py` 复算 |
| 09 · e01c987 · A1、A2 | `verify_http.py` 在 UI 新建项目、登记版本和场景，换服务应无需改平台 | [8 批](evidence/14/http.jsonl) 9 个不同版本指纹，16 条消息、收件和最终尝试匹配。10 通过、1 业务失败、5 异常。other 命中第二服务，双通过但跨主机 REVIEW | [标准库换算服务](../deploy/example.py)只测受控标量契约，清单由部署者维护 |
| 09 · A3–A5 | 同一脚本及 [HTTP 测试](../engine/tests/test_http_target.py)应拒绝越界、漂移、缺证，断连不自动重发 | 未登记地址等 400，307 未跟随，超大响应、错误部署未通过，超时和断连均各一次收件。16 次原结果 PUT 200，收件仍为 16。[Java 验证](../server/src/main/java/io/evalgate/evaluation/Evidence.java)核对来源、规则和事实 | 依赖可信 DNS 和 Worker，不保证外部恰好一次。无生产鉴权验收 |
| 10 · a0866a9 · A6 · PRD A | `verify_apps.py`、`check_apps.py` 核对首次可见、丢包、关联错误和无读端 | [任务 1–3](evidence/14/apps.jsonl) 工单基线 0→1→1，重放省略凭证。断链两组均 BLOCK，原可见断言未检出。撤销观测 REVIEW。无写、重复写另由[替身测试](../engine/tests/test_handoff.py)覆盖 | 合成诊断、真实路由、临时 SQLite。注入一种关联错误。丢包无同条件原单例，用户查询未验证 |
| 10 · A7 · PRD B | 同上，以 final_plan 独立映射两天，区分草案和降级 | [任务 4–13](evidence/14/apps.jsonl) 原字段 5 批 REVIEW，包括别名漏检。映射组 9 检出跨天 poi-1，10、11 降级后双通过，12 歧义、13 超时 REVIEW。原名称规则对同名异 ID 草案误报，别名漏报 | 每应用一个提交，真实图与模拟模型、地图。未证明两个同名点均保留到最终行程，未比较两次发布 |
| 11 · 8cda1c4 → f270867 · A8 | 仅 `check_model.py` 离线验证封存顺序、指纹、唯一调用、分母与用量 | [24 条历史真实调用](evidence/11-model.jsonl)，deepseek-flash 同模型两种提示。按 case、repeat 和 side 归组，各 12/12，改善 0、退化 0、未变 12、不可比 0。各 4 题 × 3 次，无输出波动 | 仅实验驱动记录用量，平台通用计费未实现。实际扣费未知。未新增调用 |
| 12 · 3b9fac8 · A9 · 放行条件 | `verify_gate.py` 必须按最终断言、可比条件和严重性判定，重传、迟到、重启不改建议 | [矩阵](evidence/14/gate.jsonl) 15 对、30 项，28 次结果重传 200，2 项缺失，迟到 409。MySQL、API、Chrome 一致。见下表 | 仅已声明条件，无法检测隐藏的模型或数据变化 |
| 13 · 4801487 · A10 | `observe.py 3` 现场查队列与暂存，`check13.py` 复核故障 | [现场追踪](evidence/14/trace.jsonl)消费者 1、工作积压 0。[七组归档](evidence/13-fault.jsonl)14 次生效，11 通过、1 异常、2 明确缺失，重复生效与未解释丢失均 0 | 13 故障未重注，2 条缺失不计通过。归档保留旧回调 REVIEW 和死信各 1 |
| 13–14 · A11 | `check13.py` 重算 1/2/4 实例，`node web/pages-demo.mjs 9` 应读取跨页报告 | [扩容归档](evidence/13-perf.jsonl)各三轮，详见下文。[新实跑](evidence/14/pages.json)240 项通过，100+20 对，Chrome 第 12 页能查两侧最终证据 | 无最大批次、长期负载、生产容量结论 |
| 14 · A12 · 3203a77 → 4801487 | `queue_smoke.py` 造旧记录，Flyway 升级，`gate-demo.mjs legacy 1 2`，重启和独立还原 | [迁移日志](evidence/14/flyway.txt)、[13 个 GET 对比](evidence/14/upgrade.json)，历史保留 v1 空建议，新任务 BLOCK / REVIEW。六套[清理记录](evidence/14/stacks.jsonl)残留和敏感标记命中均 0 | 已收尾的合成任务。未演练在途消息、跨机灾备或生产回滚 |

## 如何判读 10 批建议

编号仅属于 gate 栈。[门禁规则](GATE-12.md)按场景和重复号配对，费用未知。`FINISHED` 可能含异常，`TIMED_OUT` 保留缺失分母。

| 任务 | 预期与实际一致 | 核对点 |
|---|---|---|
| 1、9 | BLOCK | 关键 m 退化优先于另一对超时。两侧都失败时，修复 day_count 也不能抵消新增 cross_day_duplicates |
| 2、4 | REVIEW | 关键失败持续，或仅有 NORMAL 无关键覆盖 |
| 3、5 | PASS | 关键全过且单列 2 对非关键退化，或关键失败已修复 |
| 6–8 | REVIEW | 跨服务、标识漂移、收件后断连，均不可据此声称改善或退化 |
| 10 | REVIEW | 运行中无建议、报告 409。截止后 2 缺失，过期回调 STALE_ATTEMPT，报告不变 |

## 统计和交付边界

- [双应用](APPS-10.md)复跑 13 批，26 个执行，12 通过、3 业务失败、11 异常、0 缺失，3 BLOCK、8 REVIEW、2 PASS。每项均核对消息、追踪、独立观测、重传 200、错误认证 403、重复键 409 和操作目录回收。两组断链按一种注入计。没有证据支持线上缺陷率或收益。
- [会话 11](MODEL-11.md)任务角色交替，不能按 BASELINE/CANDIDATE 跨批统计。base 与 hint 输入 924/1020、输出各 12 token。请求中位 375/414 ms。归档价格估算合计 0.004080 元。题目少且基线满分，没有观察到改善，也不能证明等效。原授权已结束。
- [会话 13](OBSERVE-13.md)正式组各 288 项，异常均 0。吞吐中位 12.02/21.50/22.54 项每秒，排队 P95 7621/4183/3774 ms，端到端 P95 7766/4339/4093 ms。不限流对照 48/96 被拒，完成 38.05、有效通过 19.02 项每秒。单机受控 HTTP，手册列机器、配额、资源抽样和各故障恢复时间。与 06 固定等待实验不可直接比较。
- [分页实测](evidence/14/pages.json)是单次 Chrome 导航到首行可见 1079 ms，当时 JS 已用堆 7,907,392 字节。浏览器先取全量再分页。该样本未测峰值、最大 1 万执行或并发浏览。无依据拆分服务。
- [公开复算](../deploy/check14.py)核对 29 份常规报告、42 条收件、10 份门禁报告及升级、分页、清理摘要。各栈编号从头开始，[HTTP 文件](evidence/14/http.jsonl)前 8 行是页面任务，后 16 行是收件。其余[报告](evidence/14/reports.jsonl)按 stack、taskId、traceId 联查。仅保留脱敏导出，摘要无法替代原库或原日志。项目无自动部署环节。
