# 会话 20｜模型实验与离线准备记录

2026-12-31 · main 输入 fe5ebb0 · 起始工作区干净，远程一致，[19 的 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52777092602) 成功。依据 [ROUND3](ROUND3.md) 及 [实验协议](../contracts/study-v1.md)。[预注册清单](evidence/20/manifest.json)的摘要为 5a7a3579ad8bb2894285963a7c7c82016a16061dbbcc5f1fd4b6b5d969c19651。用户已批准 Flash 174 次含裁判，Pro 最多 140 次仅主实验，上限 2.40 元，/models 200。以下为变更授权之前的离线基线。

## 受阻与恢复

用户限定 DeepSeek Flash 系列。按当日[价格与别名说明](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)和[更新记录](https://api-docs.deepseek.com/zh-cn/updates/)，deepseek-flash、deepseek-v4-flash 和 deepseek-v4-flash-vision-exp 都指向 DeepSeek-V4.1-Flash-1214。不同别名、提示词或思考配置不能满足双模型要求。会话 11 是一个模型的四题实验，授权已耗尽。19 只校验模拟器。未读取账户模型列表。

1. 仍在 20。等限定范围内能独立指定两个版本，或用户明确改变模型范围。重新确认双方和裁判的接口、版本、配额、单价、调用次数、费用上限、凭证路径和人工盲核安排。裁判复用参评模型有自评偏差。只用仓库外受保护的凭证文件。
2. 重新审查独立性、题意和答案，按供应商资料更新版本与单价白名单，复跑测试。由用户确认完整预算后再封存，在首个推理请求前保存清单、数据、摘要和输入代码提交。不能用草案摘要直接调用。预算不足留在 20，缩减须重新授权和封存。
3. 获批后用 study_run.start 核对计划与批准摘要。遇到技术异常先停，保持原分母。按 study_run.summarize 离线复算，单独交付 blind.json 给人工判断。把按顺序给出的 24 个判断和表单摘要传给 study.calibrate，留存分歧原例。用脱敏观测和对应 JSONL 再跑工作台，核查每一对、签名、报告、门禁及费用来源。原始档案仅本地留存。
4. 完整实测后重新逐项验收、更新进度和交接，检查敏感信息、提交同步、验证对应 SHA 全部 Actions。当前不得交接后续阶段。

## 本轮逐项核对

|要求|状态|依据|
|---|---|---|
|基线与旧机制|通过|核对源码、签名、历史存档及前一提交 CI。check_model、check_apps、check13、check14、verify_06 只复算旧证据|
|独立样本|草案通过结构检查，未正式封存|仓库外新写 100 题，结构化 35、固定资料问答 35、工具决策 30。含 9 个无依据题，含材料注入。未使用旧题调参或运行真实推理。规范化去重覆盖 11 题库与公开 JSONL，不能证明模型训练集无重合|
|固定输入、打乱、重复、排除与消融|离线通过，真实受阻|[程序](../deploy/study.py)预排主实验 280 次、消融 10 次、裁判 24 次，总预留 346112 输入和 43264 输出。每侧首次 100 加额外 40。正式单价和总额待定|
|同系列两个模型、裁判、预算与调用|受阻|预检拒绝同模型别名。未请求付费服务，未复用历史授权。当前无真实回执和账单|
|盲核和指标|离线通过，真实受阻|[测试](../deploy/test_study.py)用独立开发数据、HTTP MockTransport、位置偏置控制和程序生成的测试标签。验证 314 个模拟请求、顺序、重复回执拒绝、预算边界、无重发、缺失分母、区间、P95。没有本轮人工标注|
|跨端证据|模拟回放通过，真实受阻|[任务 36](evidence/20/demo-summary.json)共 5 对，开发引用错误触发 BLOCK。[任务 37](evidence/20/scale-summary.json)另用 100 个开发键模拟 140 对、280 条签名，全部硬断言通过仍 REVIEW。表中耗时与金额均为构造值|
|历史快照和回归|本机通过|[重启摘要](evidence/20/reports.json)按任务号保存配对条数、门禁和摘要。重启 Java 前后 11 份一致。未修改被测应用|
|发布、远程同步和最终 CI|待完整验收|已添加离线 CI 检查。19 的 CI 不能证明这些新增代码通过远程验收|

## 可复验步骤

使用根目录 [README](../README.md) 的工具版本、独占项目和随机环境变量。JDK 21。按 [15 的三端命令](AUDIT-15.md) 运行 Maven 离线 verify、引擎 pytest、部署测试和 Web 的 generate、test、build。本轮 Java 29 通过并打包，Python 引擎 145、原部署 35、新实验 22 通过，Web 19 通过。新测试最初把 hint 当裁判解析，改为显式区分三种推理侧，原样重跑通过。

在仓库根目录用引擎虚拟环境执行以下离线命令。新题格式见协议，私有文件不随仓库提供。最后一行可选，输出目录必须尚不存在。

```powershell
$py = (Resolve-Path engine/.venv/Scripts/python.exe).Path
& $py -m pytest -q deploy/test_study.py
& $py deploy/calibrate.py
& $py deploy/study_replay.py --scale ../study-scale
```

按 README 受控 HTTP 演示启动至 smoke.py。工作台建 HTTP 项目，登记 study-a 为基线、study-b 为候选。选择 metrics-v2，下载模拟模型回放，预览并发布。重复 1 次。报告应标模拟，查看 Rdemo-1 引用错误。以下命令先核对默认五对，再换只读开发档核对大批。使用独占栈，不在共享环境更换观测文件。

```powershell
python deploy/verify_study.py
$env:EG_STUDY_FILE = (Resolve-Path ../study-scale/scale.json).Path
$env:EG_STUDY_SCALE = (Resolve-Path ../study-scale/scale.jsonl).Path
docker compose -f deploy/compose.yaml -f deploy/http.yaml up -d --no-deps eg-observer
python deploy/verify_study.py
```

[Chrome](../web/study-demo.mjs) 与 [SQL、API、独立验签](../deploy/verify_study.py)核对每个最终尝试。以 limit=50 拼接 report.pairs.items，对键排序紧凑 UTF-8 JSON 求 SHA-256。重启 server 后复查。用相同 Compose 参数清理本次独占资源并清除两个环境变量。只在确认临时数据无需留存后使用 down -v --rmi local。本机本轮临时栈已清理。

### 既有链路

- npm --prefix web run demo，任务 2–4 为 PASS、BLOCK、REVIEW，幂等重传 202 → 200。verify_http.py 任务 5–12 共 16 项核对。verify_gate.py 任务 13–22 十批及重启通过。
- verify_dataset.py 任务 23–25 核对 200、202、200 条，历史不变。verify_metrics.py 任务 26 BLOCK，27 未签名 4 条 REVIEW。verify_trajectory.py 任务 28 核验 114/120，6 项缺证。
- verify_rag.py 任务 29 手算 9 对 BLOCK、30 历史回放 28 对 REVIEW，旧向量与重排名分开，均未调用模型。
- queue_smoke.py --interrupt-broker --crash 两批代理恢复。任务 33 和 34 各两个 REPORTED，35 含一个 EXPIRED 和两个 REPORTED。最后一次故障的租约等待期内开始了开发回放，不把恢复时长作为性能基准。
