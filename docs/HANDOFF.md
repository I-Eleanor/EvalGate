# 第三轮｜16 数据集导入与版本管理交接

I-Eleanor/EvalGate · main · 输入 bf16249 · [实现 81505e5](https://github.com/I-Eleanor/EvalGate/commit/81505e5e7ce0bcd72df28c8cacda606aa99c673b) · [Actions 52537947140 通过](https://github.com/I-Eleanor/EvalGate/actions/runs/52537947140)

16 初版通过后，交接版 654c9b8 的 CI 出现冲突后发布超时，已修正表单和浏览器同步检查，见[复盘](DATASETS-16.md)。最终交接提交用 `git log -1 -- docs/HANDOFF.md` 定位，须核对远程 main 和相同 SHA 的 push CI 成功。若未通过，留在 16。17 仅待新对话手动开始。

- [实测与复验](DATASETS-16.md) · [证据](evidence/16) · [学习](learning/16-datasets.md) · [进度](PROGRESS.md) · [风险](KNOWN_ISSUES.md)。三端 145 项通过。Chrome 空项目 100 条初版、101 条新版和旧版复跑。602 项最终结果、收件、重启报告匹配。固定样本、单条 HTTP、门禁、队列故障均通过。临时环境已清理。
- 仍限受控隔离网络和脱敏数据。沿用 V3、http-v1 与 equals-v1。额外敏感名称检测只在批量入口。数据不可原地修改，换序改变摘要。没有付费调用、改动被测应用或开发通用评测器。旧模型、双应用及性能记录仅离线复算。
- 下一会话先读 [第三轮标准](ROUND3.md)、[路线图](ROADMAP.md)、[审计](AUDIT-15.md)。重点核对 Targets、JsonLines、Catalog、Evidence、QualityGate、Python http_target、浏览器契约、版本快照及历史回归。按单阶段规则交接，仓库外个人资料严禁提交。

## 仅在 16 交接提交 CI 通过后复制至新对话

继续开发 EvalGate，第三轮会话 17「通用评测器和指标契约」。GitHub 为 I-Eleanor/EvalGate，以当前 EvalGate 工作区为准，分支 main。第二轮基线 c903d5f，第三轮审计 bf16249，会话 16 实现 81505e5，交接版用 git log -1 -- docs/HANDOFF.md 核对。先确认本地与远程 SHA、工作区和对应 GitHub Actions 成功。若 16 未通过，留在 16 修复。

请先读 README.md、AGENTS.md、docs/HANDOFF.md、PROGRESS.md、ROADMAP.md、ROUND3.md、AUDIT-15.md、PRD.md、KNOWN_ISSUES.md、DATASETS-16.md、ARCHITECTURE.md、DATABASE.md、API.md、DECISIONS.md、VALIDATION.md 和相关契约、代码、测试。仓库上一级的个人交接补充 仅限本机读取，禁止公开。

本对话只做会话 17。严格执行 docs/ROUND3.md 共同与 17 专项标准。保留 v1 和不可变历史，新增受控、版本化的评测器和指标契约，贯通工作台、Java、Worker、存储、报告。允许有长度上限的脱敏文本、结构化结果和证据引用，至少支持精确匹配、结构校验、数值容差。核心只加载受信规则，不执行用户上传脚本。关键业务断言必须有独立证据，不能接受被测方自报通过。

由你主导实现、测试和修复，简明解释关键取舍。实际验证边界值、类型不符、未知版本、缺证、伪造结果、越界数据和旧快照复跑，回归 JSONL 导入与版本管理、固定样本、HTTP、队列和门禁。禁止修改被测应用、调用付费模型或提前开发会话 18。失败先定位修复并重测，不降低标准。受阻留在原编号，说明恢复步骤。

逐项给出命令、预期、实际与证据，区分新实测与归档复算。更新源码、测试、契约、说明、交接、学习档案、进度和风险。检查敏感信息，提交同步 GitHub，等待 Actions 全部通过，确认本地与远程一致。全部验收通过后才给会话 18 完整开场白。只做本阶段，完成后立即停下并提醒我换对话，禁止自动进入下一阶段。
