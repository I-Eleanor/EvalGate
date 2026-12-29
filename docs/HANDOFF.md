# 13 已完成｜14 待新对话开始

2026-12-29 · I-Eleanor/EvalGate · main · 输入 3b9fac8。交付版本用 git log -1 -- docs/HANDOFF.md 定位，核对对应 GitHub Actions。

[13 手册与复跑](OBSERVE-13.md) · [故障](evidence/13-fault.jsonl) · [性能](evidence/13-perf.jsonl) · [验证](VALIDATION.md) · [限制](KNOWN_ISSUES.md) · [练习](learning/13-observe.md)

Java 发布、回调和收尾日志串联 Worker、目标与暂存。python deploy/observe.py 在运行中的普通栈读取队列和积压，追加 taskId 查追踪。python deploy/check13.py 在根目录离线复算，不需要容器或凭证。

七批故障 14 笔实际写入，11 通过、1 执行异常、2 已解释缺失，重复生效与未解释丢失均为 0。隔离卷销毁前记录非法消息死信 1、旧回调 REVIEW 1。正式扩容九批，1/2/4 Worker 中位 12.02/21.50/22.54 项每秒。单独关闭限流对照 48/96 被拒。仅是单机受控 HTTP。未测最大批次、真实模型容量或生产恢复。

Java 17、引擎 75、部署 29、Web 12 项通过。V2 → V3 旧报告与重启、固定样本、Chrome、队列、独立 HTTP 8 批、双应用 13 批和门禁 10 批复跑通过。会话 11 只做离线复算。所有本次独占栈已清理。14 的入口为 [ROUND2](ROUND2.md) 与 [AUDIT-08](AUDIT-08.md) A12，先按 [README](../README.md) 干净复现。CI 只复算 13 归档，真实故障和性能驱动须分开在全新独占项目运行。

## 会话 14 完整开场白

继续开发 I-Eleanor/EvalGate，目录 D:\codex\internship\EvalGate-work，分支 main。首轮 5f6c952，第二轮规划 8fe50a4，审计 1715a26，HTTP e01c987，双应用 a0866a9，模型封存 8cda1c4、归档 f270867、日志修复 3203a77，门禁 3b9fac8。会话 13 交付版本用 git log -1 -- docs/HANDOFF.md 定位。先核对工作区、远程 main 和对应最新 GitHub Actions。

阅读 AGENTS.md、README.md、docs 下 HANDOFF、PROGRESS、ROADMAP、KNOWN_ISSUES、PRD、ROUND2、ACCEPTANCE、AUDIT-08（重点 A12 和会话 14 验收条件）、HTTP-09、APPS-10、MODEL-11、GATE-12、OBSERVE-13、ARCHITECTURE、DECISIONS、DATABASE、API、VALIDATION、SYSTEM_TESTS、learning/11-model、learning/12-gate、learning/13-observe，以及上一级 EvalGate-HANDOFF.local.md（仅本地读取，禁止公开）。核对相关源码、接口契约、测试、部署和历史证据。

本对话只做第二轮会话 14「端到端产品验收与交付」。请主导技术验收和必要修复，说明关键取舍。用干净检出和空库按公开说明独立构建启动，确认第三个受控 HTTP 目标无需两个旧仓库。逐条对照 v0.2，复跑三端、固定样本、Chrome、队列故障、09 独立 HTTP、10 两个应用的隔离工作台流程、12 门禁矩阵，核对历史数据升级、重启读取、接口兼容、清理与 13 故障及性能证据。只在全新独占隔离环境做故障注入。会话 11 只允许离线复算，跨批按 side 分组，各 12/12、12 对未变化，未观察到业务改善。分清实际运行与归档、模拟依赖与模型、缺失与未解释丢失。

逐项记录命令、版本、预期、实际和证据位置，归档演示、复现、升级、清理、限制与个人贡献，更新验收、验证、风险、学习档案、进度和交接。保持平台独立通用，两原应用只读。禁止复用模型授权或发起真实模型调用、泄露凭证、操作生产、自动发布、将隔离数据外推、额外拆服务或增加新阶段。提交并同步 GitHub，核对远程版本和 CI。未通过留在 14，全部通过后按 AGENTS.md 使用本轮结束标志。只做本阶段，完成后停下并提醒我换对话，不自动开启下一轮。
