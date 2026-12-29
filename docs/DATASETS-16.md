# 16｜数据集导入与版本管理

2026-12-29，main，输入 bf16249，前轮 c903d5f。开工时 GitHub、origin/main 与本地一致，15 的 push 工作流成功。[验收依据](ROUND3.md) · [学习记录](learning/16-datasets.md) · [接口](API.md) · [数据与事务](DATABASE.md)

## 操作步骤

1. 按 [README](../README.md#受控-http-演示) 构建、启动独占 HTTP 环境。展开「接入 HTTP 目标」，新建项目，将 stable、correct 分别登记成两个显示名。这是独立换算服务的两种受控部署。普通 Compose 不附带该服务。
2. 展开「数据集」，下载 [模板](../web/public/dataset.jsonl)。一行一个 JSON 对象，用 UTF-8 保存。caseKey 区分大小写，severity 选 CRITICAL 或 NORMAL。input 与 expected 各 1–32 个字段，字段名为英文字母开头的字母、数字或下划线，至多 32 位，避开凭证和命令类名称。值限有符号 32 位整数和布尔。所有名称与数据须先脱敏。
3. 输入标识 units、修订号 1，选择文件。错误按物理行号显示，每行先报一个问题。修改文件后重新选择。校验通过可翻页核对内容和关键条数。点「发布数据集」。重传结果不明时用同版同内容再次发布。切勿用新任务代替确认。
4. 保持标识，改动一行，再用修订号 2 发布。在「已发布版本」选原修订和对比修订。移位指仅行号变化，修改列出前后值。版本可跳号。创建任务前在用例集下拉框明确选 v1 或 v2，核对计划总数。发布不会改动已选任务参数。任务历史点编号，展开「任务追踪与复现配置」查看完整摘要。

![100 条预览](evidence/16/preview.png)

## 本机逐项验收

Java 21.0.8、MySQL 8.4、Python 3.12、Node 24、Chrome 158。测试执行记录见 [checks.txt](evidence/16/checks.txt)，测试实现见 [ApiTest.Imports](../server/src/test/java/io/evalgate/evaluation/ApiTest.java)、[浏览器](../web/dataset-demo.mjs)和[对账脚本](../deploy/verify_dataset.py)。

| 检查与预期 | 实际结果 | 证据 |
|---|---|---|
| 空项目至少 100 个不同用例，预览不写库 | 通过。Chrome 下载模板并回传两条，上传 100 个不同键和 100 种 cm，关键 20、普通 80。预览后版本列表仍为空 | [预览](evidence/16/preview.png) |
| 数量、体积、字段边界 | 通过。500 条发布并查库 500，501 条在第 501 行拒绝。1,048,576 字节预览通过，再加 1 字节两入口均 413。32 个字段通过，33 个拒绝 | boundsAndSnapshots、compatibleSinglePublishAndStrictImport |
| 逐行错误与脱敏 | 通过。混合文件第 2–18 行逐个拒绝，含坏 JSON、重复 caseKey、重复属性、空行、越界数、字符串、数组、非法等级和敏感字段。另测坏 UTF-8 第 2 行。错误不回显原文，发布 422、库为空。Chrome 另验第 2–5 行和隐藏发布按钮 | strictLinesAndRedaction、[错误记录](evidence/16/datasets.jsonl) |
| 幂等与冲突 | 通过。BOM、CRLF 和对象字段调序复用原 ID。预览不匹配与同版内容变化各返回 409。单条接口发布后也可从批量入口复用，旧接口重复仍为 409 | boundsAndSnapshots、compatibleSinglePublishAndStrictImport |
| 并发竞争与失败回滚 | 通过。12 个请求同时争同版，两组各 6 个不同等级的百条文件。201 一次、200 五次、409 六次，仅一个版本共 100 条。独立测试让第 251 条与第 250 条触发真实唯一索引冲突，版本增量和用例增量均 0，去除故障后同请求写入 251 条 | oneWinnerAcrossTwelveConcurrentImports、rollbackAfter250InsertsAndRetry |
| 只读历史和差异 | 通过。v2 新增 unit-101、102，移除 unit-100，修改 unit-1 预期及 unit-2 等级。读取 100+1 条比较。重新查询 v1 的全部行、ID 和摘要一致。重载页面从历史重开首份报告，任务、全部配对、配置深比较相等 | [版本差异](evidence/16/diff.png) |
| 任务、快照、分母、真实收件 | 通过。三次从页面提交，逐一核对 602 个最终结果、用例归属、等级、预期和目标回执。两侧预期差异在证据抽屉核对。重启 Java 后重读三份报告，任务相等，完整配对摘要一致 | [在线实测节选](evidence/16/datasets.jsonl) · [重启后摘要](evidence/16/restart.txt) |
| 旧能力 | 通过。固定样本三批、单条 HTTP 八批 16 条收件及回调重传、门禁十批与重启、停启 RabbitMQ、三个 Worker 中断点、死信与恢复 | [独立回归栈节选](evidence/16/regression.jsonl) · [日志](evidence/16/checks.txt) |
| 构建与回归 | 通过。Java 22、引擎 75、部署 33、Web 15，共 145 项。JAR、生成类型一致性、前端构建通过。390 px 页面无整体横向溢出 | [日志](evidence/16/checks.txt) |

### 读取数据集栈的实测记录

两套独立 Compose 环境的任务编号不可混用。重启对照归档取实现版复验的新项目 4，工作台选择 stable → correct，重复数 1。每行原始配对在执行时逐项验证。归档保留任务、首末配对、整组配对 JSON 的 SHA-256、收件统计，未保留全库。首份报告重读行不计作新任务。

| 任务 | 数据集 ID 与摘要前缀 | 两侧计划 | 通过 / 业务失败 / 异常 / 缺失 | 建议 |
|---|---|---|---|---|
| 7 | v1 #5 6a01c3570b69 | 100 × 2 = 200 | 200 / 0 / 0 / 0 | PASS |
| 8 | v2 #6 c11ef4a2dc39 | 101 × 2 = 202 | 200 / 2 / 0 / 0 | REVIEW |
| 9 | v1 #5 6a01c3570b69 | 100 × 2 = 200 | 200 / 0 / 0 / 0 | PASS |

v2 刻意将 100 cm 的期望从 1 m 设为 99 m。两侧均返回 1，产生两条业务失败和一个持续关键失败配对。gate-v2 给 PERSISTING_CRITICAL_FAILURE，符合预期。新任务 9 引用原数据集，执行 ID 独立，报告摘要自然不同。

## 复验命令与故障复盘

在根目录按 [15 复验命令](AUDIT-15.md)跑三端及四组历史检查，额外执行 `python deploy/verify_06.py`。构建前 `npm.cmd --prefix web run generate`，与提交的 api.gen.ts 比对。历史模型、双应用、扩容、升级归档仅复算。本次未调用模型或改动被测应用。

按 README 受控 HTTP 演示准备随机凭证和独占项目，启动至 smoke.py。第一套依次运行以下命令，第二套更换项目、端口和随机值，重新启动至 smoke.py 后运行末行。CI 将数据集检查放在门禁与队列故障之间，同一栈串行。

```powershell
npm.cmd --prefix web run demo
python deploy/verify_http.py
python deploy/verify_gate.py
python deploy/queue_smoke.py --interrupt-broker --crash

# 在另一套独占环境执行。可选 EG_SCREEN_DIR 指向已有截图目录。
python deploy/verify_dataset.py
```

本机还执行 `docker compose -f deploy/compose.yaml -f deploy/http.yaml restart server`，恢复后按 taskId 分页 GET report，对比任务对象，拼接 pairs.items 并对紧凑 UTF-8 JSON 数组计算 SHA-256。重启记录依次为任务号、配对数和摘要。仅在确认本次项目后执行同一 Compose 前缀的 `down -v --rmi local`，两套临时环境均已清理。

- 初次手算坏行漏计一条，按物理行 2–18 修正为全部 17 条。测试账号无 SUPER 权限，改用测试库临时唯一索引。索引首次与 500 条数据重叠，隔离故障前缀后重测。保留全部样本，未调整 MySQL 权限。
- 浏览器首次按标签文本精确匹配下拉框超时，改用角色和控件名。重跑完整流程。敏感标识的扩展检测限定在批量入口，旧接口 tokenCount 兼容性有独立断言。回归栈运行早于这次兼容修正，最终代码在本机重跑三端测试和数据集栈，完整串行回归以对应提交的 Actions 为准。

## 远程复验

[81505e5 的 GitHub Actions 52537947140](https://github.com/I-Eleanor/EvalGate/actions/runs/52537947140) 成功。Linux 同一隔离栈顺序验证固定样本、单条 HTTP、门禁矩阵及重启、JSONL 工作台与 602 条收件、队列停启及中断恢复、清理。实现提交推送前后核对 GitHub main，工作区干净。

### 交接版 CI 复盘

仅改交接文档的 654c9b8 在 [52539528578](https://github.com/I-Eleanor/EvalGate/actions/runs/52539528578) 暴露间歇失败。Nginx 记录 v1 新建 201、重传 200、改内容冲突 409，随后 30 秒没有 v2 POST。超时发生在表单操作到请求发出之间。日志不足以证明某个浏览器事件是唯一原因。

改为让发布按钮的 disabled 直接跟随请求状态，等待新预览可见、冲突提示消失，验证表单有效且修订号已更新，再点击并断言请求实际携带的修订号。没有增加重试或延长等待时间。另起隔离栈，在同一数据集交替提交 100 和 101 条文件，每次先以旧修订号得到 409，再用下一号得到 201，连续检查 v2 到 v21。完整验证仍要求三批、602 项和历史内容完全一致。[修复后记录](evidence/16/recheck.txt)
