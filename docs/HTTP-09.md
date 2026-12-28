# 09｜受控 HTTP 接入与实测

[启动与手动操作](../README.md#受控-http-演示) · [页面自动化](../web/http-demo.mjs) · [独立核对脚本](../deploy/verify_http.py) · [逐次记录](evidence/09-http.jsonl)

## 谁能改变执行行为

部署方维护[清单](../deploy/http-targets.json)，Java 和 Worker 启动读取同一份 EVALGATE_TARGETS 文件，未指定时没有 HTTP 目标。每个条目绑定一个服务和部署标识。新增同契约服务时，在隔离网络启动独立服务，为清单增加如下条目，把对应的独立随机值只注入 Worker 和该服务，再重建两个读取者。保留旧引用以便复现，不在已有版本下替换映射。

```json
{"alternate":{"host":"eg-alternate","credentialRef":"EG_TARGET_ALT","deployment":"release2","timeoutMs":1500}}
```

- 仅信任受控 Compose DNS，服务名匹配 `eg-[a-z0-9-]{1,48}`。目标引用与 deployment 采用目录符号标识。credentialRef 只能引用 `EG_TARGET_[A-Z0-9_]{1,40}`，值为 24–256 个 ASCII 字母、数字或 . _ ~ -。禁止复用平台凭证。示例两实例共享本次合成测试凭证。
- GET /api/v1/projects/targets 仅返回每个引用的 contract、deployment、timeoutMs、replay 和 mappingHash。后者为 [host,credentialRef,deployment,timeoutMs] 的摘要。工作台以 http-v1 建项目，POST 版本提交 label、targetRef、configSnapshot，快照必须精确匹配。Java 规划时复核，Worker 再算指纹和本地映射，漂移或缺凭证时停止出站。版本指纹覆盖 [adapterKey,targetRef,configSnapshot]，摘要统一为紧凑 JSON、对象键排序、UTF-8、SHA-256，参与跨语言计算的字段限 ASCII。显示名不选 HTTP 行为。规则、用例、数据摘要另随套件冻结。
- 用例沿用 [OpenAPI](../contracts/browser.yaml)。rulesVersion 为 equals-v1，fixtureRef 为 none，replayPolicy 收紧为 NEVER。input 和 expected 各 1–32 个字段，名称以 ASCII 字母开头，余下字母数字下划线，最长 32，拒绝脚本、地址和敏感控制字段。值仅限有符号 32 位整数和布尔值，支持多条严格相等断言。每个 expected 键是一条必需规则。UI 一次创建一个场景，API 可批量。用脱敏编号引用外部合成数据，不传自由文本或模型输出。
- 固定样本仍用 fixture，行为选择键为 label。Java 只允许[清单](../server/src/main/resources/fixtures.json)内的已知组合，写入 label、commit=fixture-v1、fixtureHash。重载时对比已发表用例。离线样本与 HTTP 分项目筛选，任务页和 evidence.source 分别标明来源。

## 服务契约

独立 [HTTPX 客户端](../engine/evalgate/adapters/http_target.py)只发一次 POST 到清单服务的 8000 端口 /evaluate，不继承代理、Java 认证、请求头或 Cookie，不跟随跳转。使用独立 Bearer，发送 X-Trace-Id、X-Attempt-Id、Idempotency-Key（execution.isolation_id）。预算为 100–10000 ms，含读完整响应的总截止。请求 JSON 最多 4096 字节，响应限未压缩 application/json、200、16384 字节，逐块限制。示意请求与响应如下，实际 receipt 必须原样回显操作键。

```json
{"deployment":"stable","input":{"cm":100}}
```

```json
{"deployment":"stable","receipt":"<operation-id>","output":{"m":1,"exact":true}}
```

仅使用 output 中已声明的标量，拒绝缺项、重复 JSON 键、错误部署或回执。1 与 true 不相等。合法观测不匹配为 BUSINESS_FAIL。缺证、重定向、超限响应为执行异常，超时为 TIMEOUT，传输中断可为 ADAPTER_ERROR。异常不附原文。Worker 将脱敏结果写入 SQLite，原载荷幂等回传。Java [Evidence](../server/src/main/java/io/evalgate/evaluation/Evidence.java)核对来源、任务、尝试、追踪、操作键、版本、场景、输入与预期摘要、事实和规则全集，再复算逐项相等及总结果。HTTP 的 fixtureHash 沿用字段名，含义为公开配置摘要。异常允许部分证据，不能形成 PASS。

HTTP 无自动重放能力。超时回调终结为执行异常，租约过期无有效结果记 MISSING，重复消息不能接管有效尝试。处理未知写入时按 traceId 和操作键查收件及独立业务记录，先核实再决定人工处理。用户另建任务或计划重复会生成新操作键。只允许已隔离、可安全独立执行的服务。接入并不证明外部副作用恰好一次。

## 2026-12-28 本机 Chrome 实测

Windows、Docker Linux Server 29.10.2，Java 28961、Web 28963、Engine 28962。独立标准库[单位换算服务](../deploy/example.py)两实例，100 cm，预期 m=1、exact=true。基线 stable 全部通过。下列编号仅属于最后一次验收，调试批次不合并统计。

|任务|候选引用|消息 / 执行 / 尝试|页面与收件核对|
|---|---|---|---|
|36|correct|111 / 72 / 76|双通过|
|37|wrong|114 / 74 / 78|候选 m=10，exact 仍通过|
|38|slow|117 / 76 / 80|服务等待 2 秒，800 ms 超时，候选只收到一次|
|39|other|120 / 78 / 82|同为 correct 部署，改选 eg-secondary，双通过，指纹不同|
|40|redirect|123 / 80 / 84|307 未跟随，第二服务无此操作|
|41|large|126 / 82 / 86|响应超限，无法比较|
|42|drift|129 / 84 / 88|部署标识不符，无法比较|
|43|lost|132 / 86 / 90|服务收件后断开，未再发请求|

合计 10 PASS、1 BUSINESS_FAIL、5 EXECUTION_ERROR、0 缺失。16 条临时绑定消息副本、16 个独立收件、16 个 MySQL 最终尝试一一匹配。再次 PUT 同一结果均返回 200，收件仍为 16。归档 received 来自服务 stdout，message 取自发件箱并与实际消息及追踪 ID 比对，断言来自公开尝试接口。随机认证标记和独立响应标记在抽查的浏览器 API 响应、服务日志、库导出与 Worker 暂存文件未检出，消息体检查了认证标记。未覆盖宿主内存和外部网络抓包。无业务仓库挂载、模型调用、门禁或容量结论。
