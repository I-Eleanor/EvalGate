# 会话 02 已完成｜请新开对话进入会话 03

2026-12-26 · [I-Eleanor/EvalGate](https://github.com/I-Eleanor/EvalGate) · main · [业务代码 2a6d529](https://github.com/I-Eleanor/EvalGate/commit/2a6d5294c3ecc902e967662e02d143213ca16be7)。交接文档在其后，接手用 git log -1、git status -sb 和远程 main 核对。03 待开始，原会话不得执行。

## 交付与验收

- [README](../README.md) 有运行命令。[数据库](DATABASE.md) 与 [接口](API.md) 标出已实现范围。MySQL 8.4、Flyway、MyBatis-Plus，支持项目、冻结版本、用例集、任务计划、状态及结果追溯。核心无特定应用分支。
- 本地 clean verify 9/9，12 个并发请求只建一个任务，252 行写入后故障整批回滚。验证跨项目拒绝、非法状态、最终尝试归属和配对查询。本地 Compose 启动 Java 和 MySQL，重启 Java 后项目数据保留。[代码 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/51963742718) 通过。详见[进度](PROGRESS.md)、[学习档案](learning/02-java.md)。
- 测试替身只在 Java 测试中写入结果。正常提交停在 QUEUED。未实现投递、执行回调、超时补偿和门禁计算。无真实模型、真实应用、性能或缺陷检出结论。复验前检查 Docker。见[已知问题](KNOWN_ISSUES.md)。
- 上一级 EvalGate-HANDOFF.local.md 仅供本地读取，禁止提交、打包或公开。重写交接单须保留此提示。用户希望 AI 主导，简明说明关键取舍，参与核心代码阅读、故障分析和验收。

## 03 范围与停止条件

遵循[路线图](ROADMAP.md)与[验证计划](VALIDATION.md)。适配器隔离应用特有的调用、夹具和断言，共用结果与证据结构。使用固定样本分别验证两应用，能区分 PASS、BUSINESS_FAIL、EXECUTION_ERROR，检出受控错误且可追溯。工单重放必须省略 access_key，丢包组不能假定用户持有凭证。行程按可核实实体对照。禁止把模拟检出写作真实缺陷。不接正式队列、Worker 回调闭环或前端，不重建已有 RAG、Agent 或评分脚本。验收、同步、交接后停下。

## 新对话开场白

> 继续 I-Eleanor/EvalGate 会话 03「Python 评测引擎」。先读 AGENTS.md、README.md、docs/HANDOFF.md、PROGRESS.md、ROADMAP.md、KNOWN_ISSUES.md、全部设计文档及仓库上一级的 EvalGate-HANDOFF.local.md（仅本地读取），核对 main 最新提交。沿用 D01–D16，由你主导开发，简述关键取舍。只做 Python 评测引擎和智扫通、旅游规划助手两个适配器，用固定样本验证成功、业务失败和执行异常，注入可控错误并保留脱敏证据，覆盖工单首次响应可见与丢失两组。保持核心通用，不接正式队列、不开发页面、不调用真实模型。实际运行测试，同步 GitHub，更新交接、进度和学习档案。只做本阶段，完成后停下并提醒换对话。
