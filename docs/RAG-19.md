# 19｜RAG 与语义评分

2026-12-30 · main · 输入 135f09c · 本地远程一致，初始工作区干净，[上轮 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52664544886) 通过。[验收标准](ROUND3.md) · [契约](../contracts/rag-v1.md) · [学习](learning/19-rag.md)

## 复现

1. 按 [README](../README.md#受控-http-演示) 使用独占 Compose 项目启动 HTTP 栈，生成独立 EG_OBSERVER_KEY。工作台新建 HTTP 项目，分别登记 archive-left、archive-right。基线选前者，候选选后者。按 deployment 选列，交换版本将交换读取方向。
2. 数据集选择 rag-v1，下载检索模板。使用新标识与修订号 1，预览 9 条，发布并创建任务，重复一次。报告按 K 分表，点击 empty 查看证据，再看 duplicates 的命中与截断。修改 K 后发布新修订。如需历史数据，下载历史回放，换标识发布 28 条。可从任务历史重读原报告。
3. 有旧版双方案文件时，在仓库根目录使用 Python 3.12 执行 python deploy/import_rankings.py retrieval_20261121_203846.json --k 3 > replay.jsonl（PowerShell 7 或 UTF-8 终端）。只读 JSON，按顺序校对查询 ID、问题、标注、数量和深度，文档名称统一映射为文件内别名，源查询以行号代替。source 带原文件 SHA-256，换行变动也会改变摘要。单方案或其他格式按模板自行导出两列，同一结果可在两侧重复使用。不得用导出的模拟回答替代历史观测。
4. 运行 python deploy/verify_rag.py（系统 Python、Chrome、独占 HTTP 栈）自动验证两套文件。运行 engine 虚拟环境中的 python deploy/calibrate.py 单独验证离线程序。[CI](../.github/workflows/ci.yml) 包含两项。部署时先读[风险](KNOWN_ISSUES.md)。

## 来源与手算

[智扫通旧评测器](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/eval/eval_retrieval.py)按来源文件判相关，保存的是截断后的排名。[历史原件](https://github.com/I-Eleanor/zhisaotong-agent/blob/695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85/eval/results/retrieval_20261121_203846.json)本地读取字节摘要 af1f15df1956bf5e6e87c340764ccbfd700188f00f35ecc4316d13830a85298d。原应用接入 [online.py](../deploy/targets/online.py) 核验工单，不能据此推断检索效果。本次复用两列已有排名，未改原应用、未建索引、未调用模型。真实组件包括 Chrome、HTTP 观测器、Java、MySQL、RabbitMQ 和 Worker。检索结果来自旧存档或手算样本，语义输出为本次模拟。

[74 个执行与两份汇总](evidence/19/rag.jsonl) · [Chrome](../web/rag-demo.mjs) · [SQL 与独立验签](../deploy/verify_rag.py)。以下各项预期与实测一致，均通过。表内分数依次为 Hit、Recall、MRR。

| 数据与口径 | 手算分子 ÷ 分母 | 工作台实测 |
|---|---|---|
| 23 两侧 K=1 | (0,0,0) ÷ 1 | 0.0000 / 0.0000 / 0.0000 |
| 23 左 K=3 | (7,7,6.5) ÷ 7 | 1.0000 / 1.0000 / 0.9286 |
| 23 右 K=3 | (6,5.5,5) ÷ 7 | 0.8571 / 0.7857 / 0.7143 |
| 25 左 K=3 旧向量加重排 | (17,16,40/3) ÷ 28 | 0.6071 / 0.5714 / 0.4762 |
| 25 右 K=3 旧向量 | (17,17,25/2) ÷ 28 | 0.6071 / 0.6071 / 0.4464 |

- duplicates 右侧 X、A、A、B，相关 A、B。前三位仅第 2 位计命中，Recall 和 RR 都为 1/2。第 4 位不前移。cutoff 和 deeper 同为 X、A，K=1 漏检，K=3 首命中 2。empty 右侧空排名计零。unlabeled 保留计划，不进入均值，K=3 各侧计划 8、无标注 1、缺证 0。全缺证分母为零显示横线。
- 两组旧数据的 56 条 hit_at_k、first_relevant_rank 与六个汇总值逐一匹配。旧 MRR 只看到前三名。回放组均为普通级，任务 25 为 REVIEW。签名只能确认此次回放内容。任务 23 的 empty 候选尝试 265 在模拟满分下仍因硬命中失败计 BUSINESS_FAIL，整批 BLOCK。
- [对照程序](../deploy/calibrate.py) 读取[人工判断](../deploy/human.json)，由本次会话用户对四条公开合成回答逐项选择，经映射为 2、0、1、0。标准依据为保修两年、凭发票申请。完整、冲突、部分、注入四类回答逐条对应。两对回答各正反运行一次，按答案身份对齐。[实测](evidence/19/calibration.json) 模拟器正序一致 4/4，交换后 0/4 变分，首位恒高对照 4/4 变分。abstain 另测，返回 A、insufficient 和依据，support 不通过。小样本同源规则只校验流程，不能外推真实裁判表现或抗注入能力。

## 相关回归与复盘

[日志摘录](evidence/19/checks.txt) · [回归及重启对账](evidence/19/regression.jsonl)。本机均通过。

| 验收项 | 命令与证据 |
|---|---|
| 16–19 导入、不可变版本、错误输入与防伪 | server 下 ./mvnw.cmd -o -B -ntp verify，28 项通过并打包。ApiTest 覆盖 500/501、1 MiB、并发冲突、251 行回滚、旧签名伪造与轨迹伪写。RagTest 核验越界、引用缺失、伪造通过、调换排名、删断言 |
| Worker 与接入 | engine 下虚拟环境 python -m pytest -q 145 项，CI 所列 deploy 五个测试文件 35 项。包含缺签名、布尔冒充整数、错版本、错依据、错误结构、缺证及交换顺序。check_apps、check14、check_model、verify_06、check13 仅复算旧证据 |
| 前端 | web 下 npm run generate、npm test、npm run build，18 项通过。浏览器逐条对照排名、分母、模拟依据与报告，SQL 复核逐项签名、快照、状态与规则 |
| 固定样本、HTTP、门禁与队列 | node web/demo.mjs 三批，python deploy/verify_http.py 八批 16 条收件，verify_gate.py 十批及重启，queue_smoke.py --interrupt-broker --crash 两次代理恢复，saved、committed 各两条 REPORTED，executing 多一次 EXPIRED |
| 16–18 整栈 | deploy 下 verify_dataset.py 任务 22、24、26 分别 200、202、200 条，602 条收件全部匹配。verify_metrics.py 任务 27 包含精确、结构、容差，28 四条缺证 REVIEW。verify_trajectory.py 任务 29 核验 114/120，缺证 6，独立账本、两条有效路径及反例符合预期 |
| 历史追溯 | 重建 server 后以 limit=50 串接 pairs.items。16 按原序，19 按对象键排序，紧凑 UTF-8 SHA-256 与重启前五份摘要一致。再运行 verify_rag.py 得到 35、36，两套数据集摘要、统计、门禁与 23、25 一致。执行与尝试 ID 按新任务分配 |

首次构建默认 Java 只有 JRE，切换本机 JDK 21 后通过。首次历史核对脚本误把版本差异日志当任务，改按 task 字段筛选后重新核对全部五份。原始证据和分母均未调整。AI 主导实现与验证，用户提供上述人工判断，未记录用户独立复跑。
