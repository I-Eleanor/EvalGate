# 会话 04 已完成｜请新开对话进入会话 05

2026-12-26 · [I-Eleanor/EvalGate](https://github.com/I-Eleanor/EvalGate) · main · 代码 da54c85 · 归档提交在代码之后。先核对 git status -sb、git log -1 与远程 main。05 待开始，原会话不得执行。

## 交付与复验

- [启动说明](../README.md)和[内部协议](API.md)。Java 事务发件箱、持久队列、发布确认、认领、续租、幂等回写、过期扫描和结果查询已接通。Python Worker 独立进程，每实例独占 SQLite 卷。并发和预取均为 2。固定样本不依赖 Redis。
- [验证索引](VALIDATION.md)和[学习档案](learning/04-queue.md)。本机 Python 48 项通过，Java 完成测试编译。Docker Desktop 旧套接字访问失败。实际 MySQL、RabbitMQ、Java 和 Worker 在 [Linux CI](https://github.com/I-Eleanor/EvalGate/actions/runs/51969993572) 复验。覆盖停队列、重复投递、超时再试、迟到、冲突和三处进程中断。
- [风险和恢复](KNOWN_ISSUES.md)。调度默认在 Compose 启用。内部接口不得暴露到浏览器。报告只返回已存配对，汇总通常需要再等一个扫描周期。verdict、reasons 与成本可能为空。未验证真实应用、模型、共享限流及部署性能。
- 仓库上一级 EvalGate-HANDOFF.local.md 仅供本地读取，禁止提交、打包或公开。重写交接单须保留此提示。由 AI 主导，用户参与核心代码阅读、排障和验收。

## 05 范围与停止条件

按[路线图](ROADMAP.md)做前端与联调。使用公开 API 创建任务、查看进度、比较版本并追溯失败证据。固定样本入口见 [queue_smoke.py](../deploy/queue_smoke.py)，不需要运行故障注入。不得把空门禁解释成通过。成功、失败各演示一次后测试、同步并更新交接。禁止提前做真实模型实验、正式部署压测或进入 06。

## 新对话开场白

> 继续开发 I-Eleanor/EvalGate，会话 05「前端与联调」。本地目录 D:\codex\internship\EvalGate-work。先读 AGENTS.md、README.md、docs/HANDOFF.md、docs/PROGRESS.md、docs/ROADMAP.md、docs/KNOWN_ISSUES.md、全部架构设计文档及上一级 EvalGate-HANDOFF.local.md（仅本地读取），核对 main 最新版本。沿用 D01–D16，由你主导开发，简述重要取舍。只做前端与联调，使用固定样本完成创建任务、查看进度、比较版本及追溯失败原因，演示成功和失败各一次。保持平台通用，不接真实模型，不提前做正式部署压测。实际运行测试，同步 GitHub，更新交接文档、学习档案和项目进度。只做本阶段，完成后停下并提醒我更换对话，禁止自动进入会话 06。
