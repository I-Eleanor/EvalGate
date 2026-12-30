# 会话 17｜通用评测器和指标契约

main · 前轮 c903d5f · 审计 bf16249 · 16 最终版 71060a5。17 交付 SHA 以 git log -1 -- docs/HANDOFF.md 为准。核对 GitHub main 与该 SHA 的 [push 工作流](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml) 成功后才可交接。否则留在 17 查日志、修复并重测。

[验收与操作](METRICS-17.md) · [协议](../contracts/metrics-v2.md) · [证据](evidence/17) · [学习](learning/17-metrics.md) · [风险](KNOWN_ISSUES.md)

- 保留 http-v1、equals-v1、固定样本和 V3。metrics-v2 由工作台选定，规则进入不可变快照。观测端签名，Worker 判断，Java 独立验签重算，报告显示指标与证据引用。
- 本机 Java 24、Python 140、Web 16，签名 BLOCK、缺证 REVIEW、旧版 602 项收件、重启摘要、门禁、队列恢复通过。历史模型、双应用、性能仅离线复算。
- 签名端是信任边界。演示只观察换算服务的实际输出。关键写入仍需要独立事实源。没有修改被测应用、使用付费模型或实现轨迹评测。下一会话仅待新对话启动。

## 仅在 17 对应 push CI 全部成功后复制

继续开发 EvalGate，第三轮会话 18「Agent 轨迹评测」。GitHub I-Eleanor/EvalGate，当前工作区 main。第二轮 c903d5f，审计 bf16249，会话 16 为 71060a5，会话 17 用 git log -1 -- docs/HANDOFF.md 定位。先核对工作区、本地和远程 SHA 及对应 Actions，未通过则先完成 17。

先读 README.md、AGENTS.md、docs 下的 HANDOFF、PROGRESS、ROADMAP、ROUND3、AUDIT-15、PRD、KNOWN_ISSUES、DATASETS-16、METRICS-17、ARCHITECTURE、DATABASE、API、DECISIONS、VALIDATION，及相关契约、核心源码和测试。上一级本地交接补充仅本地读取，禁止公开。

本对话只做会话 18。严格按 docs/ROUND3.md 共同和 18 专项标准，基于标准化轨迹与隔离业务观测，评测工具选择、参数、先后依赖、冗余调用、异常恢复和副作用。允许等价路径。实测至少两条有效路径和错误参数、重复写、调用失败、缺证四类反例。输出逐步证据和逐指标分母。至少一条外部受控工作流走完整工作台，明确真实与模拟组件。保留不可变历史、签名核验、v1、导入、队列和门禁回归。

由你主导实现、测试、排障，简明解释重要选择。禁止修改被测应用、调用付费模型或提前进入 19。失败修复并复验，不降低标准。逐项提供预期、实际和证据，更新源码、契约、测试、操作说明、学习、进度、风险与交接。检查敏感信息，提交同步 GitHub，等全部 Actions 通过并确认本地远程一致。全部通过后才给下一会话完整开场白。只做本阶段，完成后停下并提醒换对话，禁止自动进入下一阶段。
