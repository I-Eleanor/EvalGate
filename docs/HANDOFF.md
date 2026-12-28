# 10 已完成｜11 待新对话开始

2026-12-28 · I-Eleanor/EvalGate · main · 输入 e01c987。用 `git log -1 -- docs/HANDOFF.md` 定位交付提交，核对 main 与对应 CI。

[工作台实测与复跑](APPS-10.md) · [逐次证据](evidence/10-apps.jsonl) · [验证](VALIDATION.md) · [学习档案](learning/10-apps.md) · [风险](KNOWN_ISSUES.md)

本地 Chrome 13 批、26 次实际请求，12 通过、3 业务失败、11 执行异常，无缺失。核对消息、回调、MySQL、页面和清理。独立 HTTP、固定样本和队列故障回归通过。原测试文件 10 和 94 项通过。应用栈只在本机运行，CI 复算归档。应用提交各一个，断链由实验注入。原字段组缺 ID 导致漏检，映射组检出最终别名冲突。用户凭证丢失时未验证用户查询。未使用真实模型。

11 只在新对话启动。已有目标只用于开发反例，勿当作留出集。先核实授权、预算和隔离条件，缺项则留在 11。不得自动进入门禁阶段。

## 会话 11 完整开场白

> 继续开发 GitHub 仓库 I-Eleanor/EvalGate，目录 D:\codex\internship\EvalGate-work，分支 main。首轮基线 5f6c952，第二轮规划 8fe50a4，审计 1715a26，HTTP 基线 e01c987，以 main 上会话 10 交付提交为开发基线。先核对 git status -sb、git log -1、git log -1 -- docs/HANDOFF.md、git ls-remote origin refs/heads/main 和 gh run list --limit 3，确认远端与 CI。
>
> 阅读 AGENTS.md、README.md、docs 下 HANDOFF、PROGRESS、ROADMAP、KNOWN_ISSUES、PRD、ROUND2、ACCEPTANCE、AUDIT-08（重点会话 11 验收条件）、HTTP-09、APPS-10、ARCHITECTURE、DECISIONS、DATABASE、API、VALIDATION、SYSTEM_TESTS、learning/10-apps 和上一级 EvalGate-HANDOFF.local.md（仅本地读取，禁止公开），再核对源码、契约、测试、部署和历史证据。
>
> 本对话只做会话 11「真实模型效果对照」。由你主导设计、开发、测试与验收，简述重要方案、备选和代价。EvalGate 保持独立通用，两个原应用仓库只读，不操作生产，不泄露凭证。至少一个目标通过平台执行两种明确获授权的真实模型版本或配置。先核实授权与费用预算，涉及费用须事先获得明确批准。无权限或预算不足则仅做离线准备并留在 11 受阻，不得用固定样本或模拟结果代替真实运行。
>
> 运行前封存独立留出集及摘要、主指标、唯一变化项、模型与配置指纹、工具条件、重复次数、交替顺序、费用上限与停止条件。开发反例不得充当留出集。按场景和重复号配对，建议每侧每场景 3 次，调整须在运行前说明。主指标为该侧业务通过数除以计划执行数。列改善、退化、未变化、不可比、缺失和异常，保留逐次时延、波动、调用量、可核实用量与费用和脱敏证据。未知费用明确标未知，重传不计新样本，真实模型、模拟工具和固定样本分列，小样本不外推。
>
> 保留既有回归，禁止自动门禁、自动部署、正式压测或进入会话 12。按 ROADMAP 和 ROUND2 验收，更新相关契约、设计、风险、验证、学习档案、进度及交接。提交同步 GitHub 并核对远程版本和 CI。未通过留在 11，通过后提供会话 12 完整开场白。只做本阶段，完成后停下并提醒我换对话。
