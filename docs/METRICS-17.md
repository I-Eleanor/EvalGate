# 17｜通用评测器和指标契约

2026-12-29 至 30 · main · 输入 71060a5。开工时工作区干净，本地、origin/main 与 GitHub 一致，[16 最终 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52541465590) 成功。前轮 c903d5f，审计 bf16249。[标准](ROUND3.md) · [协议](../contracts/metrics-v2.md) · [学习](learning/17-metrics.md)

## 从工作台复现

1. 按 [README](../README.md#受控-http-演示) 设置临时环境变量并启动独占 HTTP 栈。EG_OBSERVER_KEY 须独立随机生成，仅交给 Java 和观测服务。既有项目继续选择默认 equals-v1。
2. 新建 HTTP 项目，登记 observed-stable 和 observed-wrong，给两者不同的显示名。在「数据集」选择 metrics-v2，下载[指标模板](../web/public/metrics.jsonl)。设置标识 metrics 和修订号 1，上传、检查完整规则并发布。切换协议会清空预览。
3. 选该版本、上述基线与候选，重复一次。打开报告的「查看证据」，沿引用找到同一尝试的 facts.output。第一行 100 cm 换算为 1 与 10，文本匹配和容差退化，结构仍正确。第二行刻意把整数声明成布尔，两侧都应失败。
4. 在同一项目登记 stable 和 correct，用原套件创建另一任务。两个服务均无独立签名，预期四个执行异常，REVIEW。自动化入口为 python deploy/verify_metrics.py。环境仅供隔离演示。按 README 清理本次临时栈。

## 验收记录

[三端和恢复日志节选](evidence/17/checks.txt) · [回归对账](evidence/17/regression.jsonl) · [跨端结果](evidence/17/metrics.jsonl)

| 项目与预期 | 命令与实际 |
|---|---|
| 未知协议和规则、脚本、越界值、脱敏失败均拒绝 | server 下 ./mvnw.cmd -o -B -ntp verify，24 项通过，JAR 打包成功。ApiTest.metricProtocol 验 400、行错误与 422，检查未写入 |
| 伪造通过、同时改写 actual 和 output、缺签名、缺收件、错引用、异常夹带断言不得落库 | ApiTest.signedMetricsRejectForgedPass 全部拒绝，结果数 0，再提交真实失败记一次，重传复用。最大与最小整数相减未溢出 |
| 三类指标正反例、类型、上下界、缺证 | engine 下 .venv/Scripts/python.exe -m pytest -q 共 107 项通过。test_metrics.py 含 32 个参数化实例，验证正负边界、布尔与整数、额外或缺失结构键、128 与 129 字符、非法响应。另跑 CI 中 deploy 的四个测试文件，33 项通过 |
| 浏览器、接口类型、嵌套版本差异 | web 下 npm run generate、npm test、npm run build，16 项通过。修复旧比较器只保留顶层键造成的嵌套规则丢失 |
| 历史套件仍可复跑 | python deploy/verify_dataset.py 通过。Chrome 空项目 v1、v2、v1 分别 200、202、200 个执行，任务 22–24 为 PASS、REVIEW、PASS，602 条最终结果和收件逐一匹配。重读首份报告摘要不变。Java 另验 500/501、1 MiB、并发幂等和第 251 条故障回滚 |
| 既有门禁与队列语义 | node web/demo.mjs 固定样本三批通过。python deploy/verify_http.py 八批 16 个收件，python deploy/verify_gate.py 十批含重启，python deploy/queue_smoke.py --interrupt-broker --crash 代理停启和 saved、committed、executing 三处中断均恢复，执行中断保留过期尝试 |
| 签名观测与分母 | python deploy/verify_metrics.py 核对 Chrome、实际队列与 Worker、Java、MySQL 和 HTTP 收件，逐项比对 4 个执行共 8 个指标。预期 1 通过、3 业务失败、0 异常、0 缺失，BLOCK。缺证对照要求 4 个执行异常，空断言、空证据和 NULL verified_rules |

本地旧功能整栈在追加 v2 异常清空检查前运行，之后重新跑三端、打包与指标栈。最终提交的全流程以同 SHA push CI 为准。check_apps、check14、check_model、verify_06、check13 仅对归档复算。没有运行付费模型、改动被测应用或实现轨迹评测。

## 联调复盘

Chrome 选择器起初按标签全文匹配，改为按 combobox 的可访问名称定位。工作台使用哈希路由，项目参数从路由中读取。命令行默认字符集把中文单位显示为问号，核对 API 后在对账连接指定 utf8mb4，保留原文深比较。Docker 重启时遗留套接字阻断启动，退出失败实例、备份专用套接字目录后重启，未恢复出厂设置。

## 重启复核

最新构建实测任务 32 与 33 均符合上表，四条签名收件逐一匹配，四条缺证执行均无已核验规则。容器重建后逐页读取任务 22、23、24 的 report，按原序拼接 pairs.items，以紧凑 UTF-8 JSON 计算 SHA-256，100、101、100 对分别与重启前相同。[摘要](evidence/17/restart.txt)
