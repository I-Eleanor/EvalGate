# 会话 18｜Agent 轨迹评测

main · 前轮 c903d5f · 审计 bf16249 · 16 为 71060a5 · 17 为 4a6828a。18 交付版本用 git log -1 -- docs/HANDOFF.md 定位。核对本地、远程 main 与该版本的 [push CI](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml)。未全部成功就留在 18，修复并重新验收。

[工作台与逐项验收](TRAJECTORY-18.md) · [规范](../contracts/trajectory-v1.md) · [实测](evidence/18) · [学习](learning/18-trajectory.md) · [风险](KNOWN_ISSUES.md)

- 18 通过不可变套件配置工具别名和依赖，按签名调用与独立持久化行重算六项。任务 33 为 12 通过、7 业务失败、1 缺证异常，114/120 项已核验，门禁按预期 BLOCK。
- Java 26、Python 158、Web 17。固定样本、HTTP、队列故障、门禁、602 条收件、重启历史摘要和 17 防伪通过。旧应用、模型与性能仅历史复算。
- 决策、库存及审批响应、故障为模拟，HTTP、事务、独立只读核验及平台链路真实。限可信观测与单笔新增，未调用付费模型。19 仅待新对话启动。

## 仅在 18 同 SHA 的全部 Actions 成功后复制到新对话

继续开发 EvalGate，第三轮会话 19「RAG 与语义评分」。GitHub I-Eleanor/EvalGate，工作区 main。前轮 c903d5f，审计 bf16249，16 为 71060a5，17 为 4a6828a，18 用 git log -1 -- docs/HANDOFF.md 定位。首先核对工作区、本地与远程 SHA 及对应 Actions，未通过则先完成 18。

阅读 README.md、AGENTS.md、docs 下的 HANDOFF、PROGRESS、ROADMAP、ROUND3、AUDIT-15、PRD、KNOWN_ISSUES、DATASETS-16、METRICS-17、TRAJECTORY-18、ARCHITECTURE、DATABASE、API、DECISIONS、VALIDATION，相关契约、核心源码、应用接入、历史检索结果及测试。上一级本地交接补充仅限本地读取，禁止公开。

本对话只做会话 19。严格按 docs/ROUND3.md 共同和 19 专项标准，统一导入检索排名与标注，复用已有结果，手算对照 Hit@K、Recall@K、MRR，覆盖重复文档、空集、无标注和截断。语义裁判输出量表、依据与弃权，以人工标注对比、交换顺序、无依据回答和提示注入反例校验。无效输出不得放行，裁判不得推翻硬断言。只验接口和离线校准程序，真实裁判校准留到 20。贯通工作台及报告，保留 16–18 的导入、版本、快照、签名、防伪、轨迹、旧协议、队列与门禁回归。

由你主导实现与排障，简明说明取舍。禁止修改被测应用、调用付费模型、执行上传脚本、破坏历史数据或提前开发 20。区分新实测、模拟、真实组件和历史复算。失败定位修复并复验，不降低标准。逐项记录预期、实际和证据，更新源码、测试、契约、操作说明、交接、学习、进度及风险。检查敏感信息，提交同步 GitHub，等全部 Actions 通过并核对本地远程版本。全部通过后才给下一会话完整开场白。只做本阶段，完成后停下并提醒换对话，禁止自动进入下一阶段。
