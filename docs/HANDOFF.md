# 会话 03 已完成｜请新开对话进入会话 04

2026-12-26 · [I-Eleanor/EvalGate](https://github.com/I-Eleanor/EvalGate) · main · [代码 62593a2](https://github.com/I-Eleanor/EvalGate/commit/62593a264dc8f1bf3051a2e401ffad306009223a)。归档提交在代码之后，接手先核对 git status -sb、git log -1 和远程 main。04 待开始，原会话不得执行。

## 交付与验收

- [README](../README.md) 提供离线命令。[核心](../engine/evalgate/core.py) 按单场景执行，受控注册、计时、分类、摘要与脱敏观察。两个应用通过 [样本入口](../engine/evalgate/samples.py) 注册。另有无业务字段的 counter 测试。
- 本机 Python 39 项测试通过。[代码 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/51967567828) 通过。[16 行证据](evidence/03.jsonl) 复跑除耗时外一致，3 条通过、7 条业务失败、6 条执行异常。按[验证索引](VALIDATION.md)与[学习档案](learning/03-engine.md)复核。
- 工单按首次响应可见和提交后丢包分组，后者用户查询未验证。行程按实体 ID 核验，映射不唯一时标证据不足。所有注入仅使用内存替身，未跑真实应用或模型。样本编号和版本是离线标识。Java 仍停在 QUEUED，未完成执行闭环。详见[已知问题](KNOWN_ISSUES.md)。
- 仓库上一级 EvalGate-HANDOFF.local.md 仅供本地读取，禁止提交、打包或公开。重写交接单须保留此提示。用户希望 AI 主导，简明说明关键取舍，参与核心代码阅读、故障定位与验收。

## 04 范围与停止条件

依据[路线图](ROADMAP.md)、[协议](API.md)、[数据设计](DATABASE.md)和[验证计划](VALIDATION.md)，只做消息队列、并发与可靠性。使用固定样本完成 Java 事务发件箱、RabbitMQ、Python Worker 认领续租、SQLite 暂存、结果回写与补偿。验证重复投递、超时重试、进程中断、回调响应丢失、迟到与冲突结果，明确 Redis 的共享限流边界。保持适配器隔离。不得开发前端、接真实模型或提前执行正式部署压测。实测、同步、更新学习档案及交接后停止。

## 新对话开场白

> 继续 I-Eleanor/EvalGate 会话 04「消息队列、并发与可靠性」。先读 AGENTS.md、README.md、docs/HANDOFF.md、PROGRESS.md、ROADMAP.md、KNOWN_ISSUES.md、全部设计文档及仓库上一级的 EvalGate-HANDOFF.local.md（仅本地读取），核对 main 最新提交。沿用 D01–D16，由你主导开发，简述关键取舍。只做 Java 投递、Python 消费、并发控制、结果回写与可靠性闭环，用固定样本验证重复投递、超时重试、进程中断、回调响应丢失与迟到结果，说明 Redis 用途。保持核心通用，不开发前端、不调用真实模型、不做正式部署压测。实际运行测试，同步 GitHub，更新交接、学习档案和项目进度。只做本阶段，完成后停下并提醒换对话，禁止自动进入会话 05。
