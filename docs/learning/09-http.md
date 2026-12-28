# 09｜能重发结果，为什么不能重做动作

从[记录](../evidence/09-http.jsonl)第 4 行开始。任务 37、执行 74、消息 114、尝试 78。目标确实收到了 wrong 请求，返回 m=10，另一条 exact=true 通过。只有完整可核对的观测才支持业务失败。换看任务 43，服务收件后断开，缺少响应，不能推断动作未发生。

## 阅读顺序

1. [版本登记](../../server/src/main/java/io/evalgate/catalog/Targets.java)和[页面](../../web/src/HttpCatalog.tsx)。解释显示名为什么不影响 HTTP 请求，清单服务名为什么影响指纹。思考如何固定一次 AI 评测的输入与工具条件。
2. [Worker](../../engine/evalgate/worker.py)和[适配器](../../engine/evalgate/adapters/http_target.py)。顺着一次 await 读到出站和断言。区分单次读超时、总预算和租约。Agent 工具已产生副作用时，取消协程无法撤销提交。
3. [尝试服务](../../server/src/main/java/io/evalgate/evaluation/Attempts.java)和[证据校验](../../server/src/main/java/io/evalgate/evaluation/Evidence.java)。同一结果重传按尝试与摘要去重。另建任务获得新的隔离键。缺一条规则，即使其他断言全通过，也不接受该 PASS。
4. [验收脚本](../../deploy/verify_http.py)。独立收件可揭示重复请求，数据库唯一约束只能证明平台最终保存了几份结果。

## 排查练习

第一次 Chrome 脚本能建项目却选不到目标。检查公开目录已有目标，查看可访问性树发现 select 的标签带选项内容。改用 combobox 的名称查找。证据按钮的图标也带可访问名称，精确匹配文字会超时。复核时先判断任务是否已提交，避免因脚本失败重复调用目标。

独立操作建议：按[手动步骤](../../README.md#受控-http-演示)创建 wrong 和 slow 两批，各找出一条收件，口述为什么一种能判业务失败，另一种只能复核。再说明同一个回调传两遍后如何证明没有重做动作。

用户确定独立平台、审计范围与验收条件。AI 主导实现、执行测试与整理。尚未记录用户独立复验或面试表现。真实模型效果、Agent 工具写入安全和线上收益均未验证。
