# metrics-v2｜观测与指标协议

传输层仍用 http-v1 的受控目标、POST /evaluate、鉴权、隔离头、响应限制和 NEVER。新增的是套件 rulesVersion 与请求、成功响应中的 protocol，三处均为 metrics-v2。队列事件 schemaVersion 仍为 1。旧 equals-v1 的报文、比较与摘要保持原样。没有自动降级。

## 输入与规则

在 JSONL 预览和发布同时指定 query 参数 rulesVersion=metrics-v2。省略时走 equals-v1。行格式见[完整样例](../web/public/metrics.jsonl)。直接创建套件在请求体填写同名字段。input 是平面对象。expected 用稳定的指标名作键，每个值为一条规则。所有业务对象有 1–8 个不同键。键与 field 使用字母开头的 ASCII 字母、数字或下划线，最长 32。禁用敏感标识、命令字段和 passed、verdict、outcome、success 等结论字段，详见 [Metrics](../server/src/main/java/io/evalgate/catalog/Metrics.java)。禁止动态加载或解释用户表达式。

标量类型为 integer（有符号 32 位）、boolean、text（1–128 字符，不能全空格）。文本只接受 ASCII 字母数字、空格、下划线、连字符、常用汉字 U+4E00–U+9FA5 和标点 `.,!?，。！？`。拒绝常见凭证名、Bearer、sk-、连续七位数字。上传前和观测端均须先脱敏，过滤器无法识别所有隐私。拒绝浮点、null、数组和超深对象。

| op | 必填字段（仅这些及 op） | 判定 |
|---|---|---|
| exact-v1 | field、value 标量 | 类型和值均相同，字符串按原文比较 |
| shape-v1 | field、value 平面对象，值为 integer、boolean 或 text | 实际对象键集合和每个类型完全一致 |
| near-v1 | field、value 整数、tolerance 非负整数 | 绝对差 ≤ tolerance，零容差合法。小数需先约定统一整数单位 |

## 独立观测

Worker 只发 protocol、deployment、input，预期和指标不出站。独立观测服务负责调用被测方并取证。成功响应恰含 protocol、deployment、receipt、output、proof。receipt 必须等于 Idempotency-Key。output 的值为标量或一层平面标量对象，紧凑 UTF-8 最多 4096 字节。请求上限 4096，响应上限 16384。只输出可公开的事实，禁止签转被测方的通过标志。示例观测器从换算服务读取实际 m，生成显示文本和结构化读数。签名证明观测来源和完整性，无法单独证明数据库写入等副作用。此类断言必须接入受信只读事实源，没有事实就拒绝提供成功观测。

proof 为 HMAC-SHA256 小写十六进制串，密钥为独立环境变量 EG_OBSERVER_KEY 的 UTF-8 字节（32–128 个 ASCII 字母数字、下划线或连字符）。仅 Java 和受信观测服务持有。载荷为以下 JSON 数组的紧凑 UTF-8 编码。所有对象按键排序，中文原文，摘要均用 SHA-256 小写十六进制。

```text
["metrics-v2",deployment,receipt,X-Attempt-Id字符串,SHA256(input规范编码),output]
```

每个指标回传 rule（指标名）、expected（整条规则）、actual、passed、evidenceRef。引用格式为 receipt 加 `#/output/字段名`，只定位本次 evidence.facts.output，不解析 URL。Java 先核对执行身份、配置和输入预期摘要、部署、回执和签名，再逐项从 output 取值重算。每项恰一次，全部通过才为 PASS。类型不匹配但观测值合法计 BUSINESS_FAIL，缺字段或非法观测计执行异常。缺签名时 Worker 回传 INSUFFICIENT_EVIDENCE，异常只允许空证据和空断言。格式合法但验签失败的回调拒收，未成功回收的尝试按租约到期处理，门禁不可放行。
