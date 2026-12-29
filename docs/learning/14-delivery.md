# 14｜从一份报告讲清项目

[三分钟演示](../DELIVERY-14.md#三分钟演示) · [复现步骤](../REPRODUCE-14.md) · [首轮设计分工](07-interview.md) · [决策](../DECISIONS.md)

## 可核实的贡献

本人参与选题和 D01–D16 取舍，要求复用已有评测、独立核验工单和行程，区分模拟与真实调用。本人选择会话 11 的模型并批准了当次预算，明确了本轮验收边界。本次没有记录本人独立编写实现、手动复跑或现场口述。

AI 主导设计细化、三端编码、适配、测试、故障注入、归档和交付。14 的命令执行、差异调查、证据核对和文档整理由 AI 完成。下面的讲稿和操作是练习，不计为本人已完成的工作。

## 五种面试切入点

| 方向 | 展示证据与追问 | 回答要点 |
|---|---|---|
| AI 应用 | [模型归档](../evidence/11-model.jsonl)任务 6、7。为什么不能按平台角色比较提示词？ | 两侧交替先发。按 case、repeat、side 配对，计划分母各 12。四题共享重复，基线满分，hint 多 96 个输入 token，没有观察到改善。实际费用未知 |
| Agent | [应用证据](../evidence/14/apps.jsonl)任务 2、9。转人工回复和行程草案分别缺什么？ | 先用授权只读快照核对 0→1→1、票号和原诊断。丢包后无法证明用户可查。对图返回的最终实体按 ID 交叉核验，降级可能改变结果。没有证明真实模型会做出这些工具选择 |
| Python 后端 | [HTTP 适配器](../../engine/evalgate/adapters/http_target.py)与[暂存](../../engine/evalgate/delivery.py)。什么时候可以重传？ | 可以核对后重传已持久化的同一结果。目标写入到本地落盘之间仍有空窗，未知副作用时停止重放。FastAPI 提供健康检查，消费在 Worker |
| Java 后端 | [Attempts](../../server/src/main/java/io/evalgate/evaluation/Attempts.java)和[QualityGate](../../server/src/main/java/io/evalgate/evaluation/QualityGate.java)。两边都失败为什么阻断？ | gate 栈任务 9 修复 day_count，却新增 cross_day_duplicates。锁定任务，按最终尝试比较规则集合，终态与建议同事务保存。V2 报告没有新证据，保持未计算 |
| 测试开发 | [HTTP 任务 4](../evidence/14/reports.jsonl)和[反例测试](../../deploy/test_delivery.py)。双通过为什么仍复核？ | 换服务改变了未声明的环境条件。验证负例还要检查实际收件、有效尝试和清理，不能仅看退出码。归档反例可发现错配，不能代替在线运行 |

## 一次真实排查

16 条样本分类总数相同，逐行比较 [03](../evidence/03.jsonl) 时四条行程记录仍不一致。仅忽略 durationMs 后定位到 fixtureHash。用 `git diff 62593a2 5f6c952 -- engine/evalgate/adapters/trip_fixture.py` 可见新增的 reordered。摘要覆盖整个计划字典。再用首轮最终版运行相同命令，16 行一致。这个例子说明比较前要指定版本，不能为了对齐数字直接抹掉指纹。

## 可直接演练

打开[混合报告](../evidence/14/mixed.png)，遮住建议，用 45 秒说明分母、关键退化、超时和门禁优先级。再到[门禁首行](../evidence/14/gate.jsonl)指出两个候选执行与最终尝试。最后说清楚为何另建任务与重传回调的风险不同。

**项目介绍参考**　我参与确定跨应用版本回归的需求、场景调度和独立核验方案，AI 主导实现和实验。项目用 Java 管理任务与门禁，Python Worker 在隔离环境执行。双应用工作台复跑 13 批，核实了注入的工单关联错误和最终行程的别名冲突。真实模型另用合成分流题做 12 对对照，未观察到改善。
