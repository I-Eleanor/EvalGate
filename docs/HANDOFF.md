# 会话 01 已完成｜请新开对话进入会话 02

2026-12-26 · [I-Eleanor/EvalGate](https://github.com/I-Eleanor/EvalGate) · main。工程提交 `b9fabbb`，交接与设计文档在其后的 main 提交。以 `git log -1` 和远程分支为准。02 待开始，原会话不得执行。

## 已交付

- [D01–D16](DECISIONS.md) 已确认。[方案总览](01-SUMMARY.md)、[架构](ARCHITECTURE.md)、[数据模型](DATABASE.md)、[通信协议](API.md) 和[实验计划](VALIDATION.md)已归档。
- 三端工程、两个健康端点、React 预览、锁文件、Maven Wrapper、Compose、HTTP 检查和 GitHub Actions。执行命令见 [README](../README.md)。本地三端测试与构建通过，[CI](https://github.com/I-Eleanor/EvalGate/actions/runs/51943540452) 完成容器启动与三端 HTTP 验证。
- 版本、实际命令和未验证范围见[进度](PROGRESS.md)与[已知风险](KNOWN_ISSUES.md)。本地 Docker 引擎未连接。未实现业务模块、运行实际评测或调用真实模型。
- 接手时如果仓库上一级有 `EvalGate-HANDOFF.local.md`，仅本地读取。不要提交、打包或公开个人信息，重写交接单时保留本提示。用户希望 AI 主导实现，简洁解释关键取舍，参与验收与核心源码阅读。

## 后续约束

平台独立可用。智扫通与旅游规划助手只作为首批适配目标。应用特有规则、字段和凭证处理留在适配器，通用任务、存储、报告和门禁不得依赖应用代码。不重建已有 RAG、Agent 或专项评分能力。接入时区分首次响应与重放凭证，复核[工单验收分组和真实模型配对实验](VALIDATION.md)。模拟结果不能替代真实实验。

会话 02 按[路线图](ROADMAP.md)验收。优先核对 Docker 和真实 MySQL 条件。执行端仅用测试替身，不接队列，不实现 Worker、页面或真实模型。结束条件是迁移和业务查询可验证，同键并发只建一条任务，冲突、回滚和非法状态均有测试，CI 通过并完成交接。环境受阻就保留 02 并记录恢复步骤。

## 会话 02 开场白

> 继续 I-Eleanor/EvalGate 的会话 02「Java 业务后端」。先读 AGENTS.md、README.md、docs/HANDOFF.md、PROGRESS.md、ROADMAP.md、KNOWN_ISSUES.md 和相关设计，核对 main 最新提交。如有本地个人交接补充，仅本地读取。沿用 D01–D16，保持核心与被测应用解耦。只做 MySQL 迁移、项目、用例集、版本、任务及结果查询，用测试替身隔离执行端。验证并发同键只建一条任务、事务回滚和非法状态拒绝。不开发 Python 引擎、消息队列或前端。更新交接、学习档案和进度，验收后同步 GitHub。只做本阶段，完成后停下并提醒换对话。
