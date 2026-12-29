# 15｜第三轮产品完整性与源码审计

2026-12-29 · main · 基线 c903d5f。范围是设计缺口、源码走查、本地回归和历史证据复算。本次没有更改产品代码，没有重新调用模型、启动两个原应用或重跑压测。

## 结论

平台已经有独立 HTTP 运行、异步调度、结果对账和自动门禁。最大缺口是新用户要靠外部脚本把复杂任务压成简单数值才能接入；现有模型数据也不能证明能区分不同配置。下一步应让操作者在工作台自己准备一批样本，并让不同评测器留下可审计证据。无需重建消息系统或另起一套 Agent 平台。

## 证据与任务分配

| 优先级及会话 | 已有实现与证据 | 还缺什么，如何验证 |
|---|---|---|
| P0 16 | [目录](../server/src/main/java/io/evalgate/catalog/Catalog.java)已有不可变版本、最多 500 条场景与事务写入。[工作台](../web/src/HttpCatalog.tsx)每次只发一个关键用例 | 操作者无法批量校验、定位坏行和比较新旧集。以同一文件重传、混合坏行、历史复跑三组验收。复用原表和约束 |
| P0 17 | [Java 输入](../server/src/main/java/io/evalgate/catalog/Targets.java)与 [Python 请求](../engine/evalgate/adapters/http_target.py)各限制 1–32 个整数或布尔字段。[Java 回收](../server/src/main/java/io/evalgate/evaluation/Evidence.java)按相等关系核验回传 | 只改 Python 会让合法新证据也被 Java 拒绝。保留 v1，做显式版本化输入、输出与计算规则，测试旧新互通和篡改拒绝 |
| P0 18 | [业务适配层](../deploy/targets/online.py)可核验工单事实和最终行程。已有专项断言 | 无通用轨迹约束。引入有顺序的工具事件和独立业务事实，比较不同合法路径和不可见副作用 |
| P0 19 | [现有验证](VALIDATION.md)描述已有检索指标复用，当前 http-v1 只能接收预计算标量 | 缺通用排名证据和裁判校准。用人工可算的排名样本、语义标注和交换顺序实验分开验证 |
| P0 20 | [模型实验](MODEL-11.md)只有 4 个不同样本，重复 3 次，两侧均 12/12，配对无变化 | 重复不能增加独立样本量。既有题目只作开发集，新留出集封存后盲测，报告无差异也合格，禁止挑结果 |
| P0 21 | [任务 API](../server/src/main/java/io/evalgate/evaluation/TaskApi.java)提供提交查询。[尝试](../server/src/main/java/io/evalgate/evaluation/Attempts.java)对外部任务设置 NEVER | 缺用户取消与选择性重跑。按入队前、已执行、回调途中分别测竞态，未知副作用不重发 |
| P0 22 | [质量门禁](../server/src/main/java/io/evalgate/evaluation/QualityGate.java)已实现最终尝试判定与原因持久化 | 缺项目级策略快照和可比趋势。变更阈值不得改变历史报告。先做门禁规则，再展示关联指标 |
| P1 23 | [CI](../.github/workflows/ci.yml)验证平台自身构建和运行 | 缺外部项目可消费的门禁入口。示例仓库按建议映射检查状态，验证异常不放行 |
| P0 24 | [第二轮交付](DELIVERY-14.md)有独立服务、迁移和清理记录。已知 120 对报告仍整批载入 | 干净环境用新数据集、外部服务、轨迹、策略和 CI 重走流程；检查大报告分页与升级可复现性 |

## 一条结果怎么到达门禁

[任务拆分](../server/src/main/java/io/evalgate/evaluation/TaskService.java)按两侧 × 场景 × 重复数展开，上限 10000 个执行。事务登记发件箱，Worker 认领后调用目标，[结果核验](../server/src/main/java/io/evalgate/evaluation/Evidence.java)比对快照和断言，Java 只采纳最终尝试。[14 的跟踪记录](evidence/14/trace.jsonl)中任务 3 的执行 6 有尝试 6 和 7，最终只计 7。运行完成不代表建议通过；未比较到的证据不能补成成功。

## 可重复验收｜本次实际运行

PowerShell 在仓库根目录执行。使用现有本地依赖和 Docker，JDK 21，Python 3.12，Node 24。Maven 使用已缓存制品。

```powershell
Push-Location server
.\mvnw.cmd -B -ntp -o verify
Pop-Location
Push-Location engine
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -m pytest -q
foreach ($t in 'targets/test_online','test_delivery','test_model','test_observe') {
    & $py -m pytest -q "../deploy/$t.py"
}
foreach ($c in 'check_model','check_apps','check13','check14') {
    & $py "../deploy/$c.py"
}
Pop-Location
npm.cmd --prefix web test
npm.cmd --prefix web run build
```

| 检查 | 结果 |
|---|---|
| Java Maven verify（含 MySQL 测试） | 17 通过，0 跳过，JAR 打包成功 |
| Python 引擎和部署测试 | 75 + 6 + 4 + 14 + 9 通过 |
| Web | 12 通过，类型检查和生产构建通过。构建输出不入库 |
| check_model、check_apps | 离线复算 12 对均未变；双应用 13 批，12 通过、3 业务失败、11 执行异常 |
| check13、check14 | 归档复算通过，1/2/4 Worker 中位 12.02/21.50/22.54 项每秒；29 份报告、16 条独立收件、26 条双应用收件和 10 份门禁报告匹配 |

137 项自动测试全部通过。归档内的异常是受控案例结果。未经授权不重复真实调用。审计只确定当前能力、风险与后续验证方法，产品最终验收仍在 24。
