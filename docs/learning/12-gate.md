# 12｜两侧都失败，为什么仍要阻断

**练习**。打开[门禁报告](../evidence/12-gate.jsonl)第 9 行的任务 22，再搜索[尝试摘录](../evidence/12-attempts.jsonl)里的执行 53、54。先遮住 verdict，列出失败规则。两侧通过数都是零，候选修复了什么，又引入了什么？

- AI 应用与 Agent。基线只有一天。候选恢复第二天，却让同一实体 poi-1 跨天重复。用期望与实际解释为什么不能拿修复项抵消新问题。此处只用固定样本。真实工作流要核查最终交付证据，见[双应用实验](../APPS-10.md)。
- Java 后端。沿 [Evidence.verify](../../server/src/main/java/io/evalgate/evaluation/Evidence.java) → [QualityGate.compare 与 finish](../../server/src/main/java/io/evalgate/evaluation/QualityGate.java) → [TaskApi.report](../../server/src/main/java/io/evalgate/evaluation/TaskApi.java) 找到布尔规则表、任务锁和只读查询。解释为何所有执行已结束但汇总前仍返回 409。
- Python 后端。读 [verify_gate.py](../../deploy/verify_gate.py) 的 missing 和 replay_result 调用。用任务 23 说明为什么旧尝试返回 409，已入库的原载荷重传却返回 200。两者都不能再触发业务调用。
- 测试开发。先看任务 14 的退化和超时，再看任务 19 的跨服务变化。前者保留两条原因，后者不能把失败变通过当作改善。另用 [test_model.py](../../deploy/test_model.py) 的反向提交用例解释 side 和平台角色。

**实际排查**。旧页面只比较两侧终态，任务 22 会被归入持续失败。检查尝试 55、56 的规则名后，看到 day_count 恢复和 cross_day_duplicates 新失败。现按场景与重复号配对后比较每条规则，并在 Chrome 中同时检查两列规则变化。界面验收还发现差异筛选计数被截断，调整宽度后复核桌面及 390 像素布局。

**口述检查**。用 45 秒解释任务 14 为什么完成 4/4 仍要阻断，超时是否算第二个业务失败，重传为什么不会扩大分母。AI 主导设计、编码、测试和排障，尚未记录本人独立复验或口述。
