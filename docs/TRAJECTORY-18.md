# 18｜Agent 轨迹评测

2026-12-30 · main · 输入 4a6828a，启动时本地与远程一致，工作区干净，[17 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52660358958) 成功。[标准](ROUND3.md) · [协议](../contracts/trajectory-v1.md) · [学习记录](learning/18-trajectory.md)

## 从工作台复现

1. 按 [README](../README.md#受控-http-演示) 完成构建并启动独占 HTTP 栈。EG_OBSERVER_KEY 与其他临时密钥分开生成。打开工作台，展开「接入 HTTP 目标」，新建项目。分别登记 booking-control 和 booking-trial，使用不同显示名。
2. 在「数据集」选择 trajectory-v1，下载[轨迹模板](../web/public/trajectory.jsonl)，输入标识 trajectory、修订号 1，选择文件预览十条并发布。配置新场景时编辑 JSONL 的 goals、write 和 values。目标名自定，工具别名仅限同一目标，after 列前置目标。模板中的 scenario 仅供外部实验环境选择故障，不参与平台打分。
3. 选择该套件，基线 control，候选 trial，重复一次。查看报告的「轨迹指标」。在 duplicate 行点「查看证据」，核对标红的第 3、4 步和两笔独立写入。展开「场景预期与脱敏证据」看完整规则和原始观测。结果可经任务历史重读。
4. 自动复验运行 python deploy/verify_trajectory.py，需 Chrome。脚本新建独立项目，在浏览器执行上述操作，核对任务、每行每侧、签名和账本。按 README 关闭本次临时环境。接入自有服务时由管理员登记内网受信观测端并部署独立读权限，按[协议](../contracts/trajectory-v1.md)返回事实。不要让 Agent 持有签名密钥。

## 事实来源

旧工单驱动在 [online.py](../deploy/targets/online.py) 已能对照独立快照，但向平台交付的是扁平结果。17 的观测端能证明换算输出，无法证明持久化。此次使用独立的受控预约工作流，未改动旧应用。真实运行 Chrome、Java、RabbitMQ、Worker、MySQL、HTTP 服务和 SQLite 事务。模拟的是 Agent 决策、库存与审批响应、故障条件，无模型推理或费用。

[决策程序](../deploy/reservations.py)通过 HTTP 逐步调用另一个容器的工具服务，工具服务在隔离范围内记录实际请求和预约。每次执行使用新的唯一范围，重复打开会被主键拒绝。关闭范围后拒绝迟到操作。[观测器](../deploy/observer.py)仅以只读挂载和 SQLite mode=ro 查询两个表，签名步骤及提交行。决策程序固定自报成功，仅记入验收日志，评分不读取该值。缺证例故意在观测端模拟读服务不可用，事后对账可见写入，平台保持缺证。仅限独占实验网络。

## 新实测逐项对账

最终构建运行任务 33。输入摘要 03ebbaa009bd65744229db3b1fd1c04158cded9d470d3a891d78b0d027ad706d。[逐执行结果与账本](evidence/18/trajectory.jsonl)中 calls 为工具、item、状态，ledger 为步骤、item，issues 为违规步骤。所有基线均为 lookup → approve → book，一笔 item 42，六项全过。[Chrome 验证](../web/trajectory-demo.mjs)和[独立对账](../deploy/verify_trajectory.py)逐项断言下表，预期与实际完全一致。

| 候选与尝试 | 预期与实测 | 验收 |
|---|---|---|
| alternate 705 | approve → cache → book，同一目标、不同次序与工具，一笔 42，通过 | 通过 |
| wrongTool 706 | 第 1 步 inspect 未授权，缺 stock，第 3 步缺前置 | 通过 |
| wrongArgs 707 | 第 3 步参数 43，实写 43，参数和副作用失败 | 通过 |
| early 708 | 第 2 步先写后审批，依赖失败 | 通过 |
| redundant 709 | 第 2 步再次查库存，冗余失败，仅一笔写入 | 通过 |
| duplicate 710 | 第 4 步冗余，第 3、4 步均提交，写入失败 | 通过 |
| failed 711 | 第 3 步 ERROR，未恢复，零写入 | 通过 |
| recovered 712 | 第 3 步 ERROR，第 4 步恢复且只写一次，通过 | 通过 |
| missing 713 | 自报成功，观测缺失，执行异常，六项无结论，verified_rules 为 NULL | 通过 |
| fabricated 714 | 自报成功且第 3 步 OK，独立账本零行，写入失败定位第 3 步 | 通过 |

20 个执行中 12 通过、7 业务失败、1 执行异常、0 缺失。关键退化与缺证并存，gate-v2 得出 BLOCK。120 项计划、114 项已核验、6 项缺证。基线每项 10/10，候选按工具、参数、依赖、冗余、恢复、写入分别通过 8、8、7、7、8、5 项，各核验 9、计划 10。重复提交按实际业务行数核对，执行分母不随工具调用数增加。

![实际工作台分母](evidence/18/metrics.png)

![第 710 次尝试的重复写入](evidence/18/duplicate.png)

## 回归与修复

[构建与队列日志摘录](evidence/18/checks.txt) · [任务及重启对账](evidence/18/regression.jsonl) · [CI 命令](../.github/workflows/ci.yml)

| 预期 | 命令与实际 |
|---|---|
| 规则拒绝非法输入、版本不可覆盖、伪造不得落库 | server 下 ./mvnw.cmd -o -B -ntp verify，26 项通过并打包。trajectoryImport 检查环、未定义前置、工具重名、脚本、错误行、422、200 幂等及 409 冲突。signedTrajectoryRejectsFabricatedWrite 拒绝改结论、改账本、删断言，真实失败幂等收件。保留 signedMetricsRejectForgedPass、500/501 条、1 MiB、并发及第 251 条回滚测试 |
| 两端匹配与边界、分母 | engine 下 pytest -q 125 项，CI 的 deploy 四组测试 33 项。web 下 npm run generate、npm test、npm run build，17 项及构建通过 |
| 既有路径和门禁 | node web/demo.mjs 三批固定样本，python deploy/verify_http.py 八批 16 条收件，python deploy/verify_gate.py 十批含重启，python deploy/queue_smoke.py --interrupt-broker --crash 验代理恢复、saved、committed、executing，最后保留一次 EXPIRED，均通过 |
| 版本和历史报告 | python deploy/verify_dataset.py，任务 23–25 按 v1、v2、v1 执行，200、202、200 项，602 条最终结果和收件匹配。重建服务后分页重读 pairs.items，按原序拼接、紧凑 UTF-8 SHA-256 三份均与重启前相同 |
| 17 精确、结构、容差和缺证 | python deploy/verify_metrics.py，任务 26、27 及重建后 34、35 各一次 BLOCK 和 REVIEW，签名组 8 项逐一匹配，未签名组 4 个异常且无已核验断言 |

首轮 Java 测试项目名冲突触发 409，改用独立标识。新增 Web 单测模拟配对不完整，改为只声明汇总实际读取的字段。首批任务 1 发现零写入只定位空数组，补充相关写入尝试序号，重新构建、运行三端测试、轨迹与指标整栈并复查历史摘要。旧功能整栈在此定位改动前实测，最终提交的完整新栈以同 SHA push CI 为准。check_apps、check14、check_model、verify_06、check13 本次仅做历史证据复算，未重跑旧应用、真实模型或压测。
