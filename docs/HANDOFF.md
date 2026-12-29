# 12 已完成｜13 待新对话开始

2026-12-29 · I-Eleanor/EvalGate · main · 输入 3203a77，交付版本以 git log -1 -- docs/HANDOFF.md 及对应 GitHub Actions 核对。

[12 策略与演示](GATE-12.md) · [实测报告](evidence/12-gate.jsonl) · [断言摘录](evidence/12-attempts.jsonl) · [验证](VALIDATION.md) · [风险](KNOWN_ISSUES.md) · [学习档案](learning/12-gate.md)

Java 终态事务保存 gate-v2 和配对依据。旧 v1 保留空建议。10 批矩阵两次通过，含混合阻断、持久化、迟到与重传。Java 17、引擎 71、部署测试 20、Web 12 项通过。双应用 Chrome 13 批，独立 HTTP 8 批，固定样本和队列故障复验通过。两个独占栈已清理。模型仅离线复算，无新增付费授权。未做正式压测或实际发布。

13 的入口为 [08 审计](AUDIT-08.md) A10–A11 与第 4 节，沿 [09](HTTP-09.md) 受控路径验证。先按 [README](../README.md) 构建，再在全新独占栈运行 smoke.py、verify_http.py 和 verify_gate.py。旧 06 模拟实验只作参照，旧 probe 不在当前清单。勿在共享环境运行故障脚本。

## 会话 13 完整开场白

继续开发 I-Eleanor/EvalGate，目录 D:\codex\internship\EvalGate-work，分支 main。首轮 5f6c952，第二轮规划 8fe50a4，审计 1715a26，HTTP e01c987，双应用 a0866a9，模型封存 8cda1c4、归档 f270867、修复 3203a77。会话 12 交付版本用 git log -1 -- docs/HANDOFF.md 定位。先核对 git status -sb、git log -1、远程 main 和对应最新 GitHub Actions，确认会话 12 已同步且验收通过。

阅读 AGENTS.md、README.md、docs 下 HANDOFF、PROGRESS、ROADMAP、KNOWN_ISSUES、PRD、ROUND2、ACCEPTANCE、AUDIT-08（重点 A10、A11 和会话 13 验收表）、HTTP-09、APPS-10、MODEL-11、GATE-12、ARCHITECTURE、DECISIONS、DATABASE、API、VALIDATION、SYSTEM_TESTS、learning/11-model、learning/12-gate，以及仓库上一级 EvalGate-HANDOFF.local.md（仅本地读取，禁止公开）。核对源码、接口契约、部署、测试和历史证据。

本对话只做第二轮会话 13「可观测性、故障与性能复验」。由你主导设计、实现、测试和验收，简述重要决策的理由、备选与代价。沿 09 受控 HTTP 路径串起任务、消息、尝试、目标收件和回调，检查日志与凭证边界。独占隔离环境注入 MQ 中断、Worker 退出、写后响应丢失、回调丢确认、旧结果迟到、共享限流不可用，记录恢复时间、重复生效与未解释丢失，后两者均须为零，未决项可对账。按证据修复可靠性问题。固定机器、输入、配额和延迟，使用真实 HTTP 传输与受控外部依赖，1/2/4 个 Worker 各至少三轮，保留吞吐、排队、端到端 P95、异常率、资源限制和原始脱敏数据。不得宣称生产容量或真实模型吞吐。

保持 EvalGate 独立通用，两原应用仓库只读。保留三端、固定样本、Chrome、队列故障、独立 HTTP、双应用、会话 11 归档离线复算和 gate-v2 矩阵回归。跨批实验按 side 识别。禁止复用模型授权或自动调用真实模型，禁止泄露凭证、生产操作、自动发布、额外拆微服务或进入 14。更新设计、契约、风险、验证、学习档案、进度和交接。提交并同步 GitHub，核对远程版本及 CI。未通过留在 13，通过后给出会话 14 完整开场白。只做本阶段，完成后停下并提醒我换对话。
