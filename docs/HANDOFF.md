# 09 已完成｜10 待新对话开始

2026-12-28 · I-Eleanor/EvalGate · main · 09 输入 1715a26。交付提交用 `git log -1 -- docs/HANDOFF.md` 定位。对照 `git status -sb`、`git ls-remote origin refs/heads/main` 和 `gh run list --limit 3` 核查版本与 CI。

## 本次交付

[HTTP 手册与实测](HTTP-09.md) · [脱敏证据](evidence/09-http.jsonl) · [学习档案](learning/09-http.md) · [进度](PROGRESS.md)。Java 13、Python 67、Web 11 通过。独立 Chrome 8 批，16 个消息副本、收件和最终结果逐条匹配，16 次重复回调无额外请求。固定样本三组和队列故障回归通过。核准项目名后清理，无残留容器或卷。

09 首轮 CI 的候选选择异常见[排查记录](VALIDATION.md)。接手请以最新修正提交和对应 CI 为准。

## 10 的边界

先按[启动说明](../README.md#受控-http-演示)核对工具、回环端口和 Docker Server。默认栈只开放固定样本，HTTP 清单在覆盖文件。使用独占新项目与临时凭证。旧版本快照不能重新发任务。当前只支持整数和布尔字段、隔离环境、外部不自动重放。服务自报部署不构成独立业务核验。尚未通过工作台接入原应用。按[审计](AUDIT-08.md)和[路线](ROADMAP.md)验证双应用的真实路径、独立证据与清理，缺项留在 10。仅允许在新对话启动。

## 会话 10 完整开场白

> 继续开发 GitHub 仓库 I-Eleanor/EvalGate，工作目录 D:\codex\internship\EvalGate-work，分支 main。第一轮基线 5f6c952，第二轮规划 8fe50a4，审计 1715a26，以 main 上会话 09 交付提交为开发基线。先用 git status -sb、git log -1、git log -1 -- docs/HANDOFF.md、git ls-remote origin refs/heads/main 和 gh run list --limit 3 核对本地、远端与 CI。阅读 AGENTS.md、README.md、docs 下的 HANDOFF、PROGRESS、ROADMAP、KNOWN_ISSUES、PRD、ROUND2、ACCEPTANCE、AUDIT-08（重点 A6、A7）、HTTP-09、ARCHITECTURE、DECISIONS、DATABASE、API、VALIDATION、SYSTEM_TESTS、learning/09-http，以及上一级 EvalGate-HANDOFF.local.md（仅本地读取，禁止公开），再查相关源码、契约、测试、部署和历史证据。
>
> 本对话只做会话 10「两个首批应用的工作台集成」。保持平台独立，原应用仓库只读。沿用审计第 3 节十条条件，通过隔离测试服务或薄适配层接入智扫通和旅游规划助手，从 Chrome 工作台实际跑通 Java → RabbitMQ → Python Worker → HTTP 测试服务 → 幂等回调 → MySQL → 报告。保留任务、追踪、版本、实际收件、独立观测与清理证据。区分真实代码、模拟依赖、受控故障和真实发布。不得按项目名分支，不用离线记录冒充在线结果。
>
> 智扫通分别验证首次响应可见和写后丢失，核对只新增一单、关联原诊断、重放省略 access_key，丢失组用授权只读证据，用户查询标未验证。无独立证据不得通过。行程核对最终交付的跨天实体，覆盖同 ID 别名、同名不同 ID、歧义和超时，区分草案、降级和最终输出。同输入对照原测试，记录新增检出、遗漏与误报。保留 09 独立服务、固定样本及队列回归。禁止调用真实或付费模型、自动门禁、正式压测、生产操作和进入会话 11。
>
> 由你主导设计、实现、测试和验收，简要说明重要取舍。按 ROADMAP 和 ROUND2 验收，更新契约、设计、风险、学习档案、进度和交接，提交并同步 GitHub，核对远程版本与 CI。未通过留在 10，通过后提供会话 11 完整开场白。只做本阶段，完成后停下并提醒我换对话，禁止自动进入会话 11。
