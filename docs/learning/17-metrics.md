# 17｜为什么需要两次计算

沿着 [样例](../../web/public/metrics.jsonl) 看 distance。预期 2，容差 1。基线实际 1 位于边界，通过。候选 10 的差为 8，失败。两边 reading 均符合结构，因此结构正确不能推出内容正确。

跟读 [Worker](../../engine/evalgate/metrics.py)、[回调核验](../../server/src/main/java/io/evalgate/evaluation/Evidence.java) 和 [门禁](../../server/src/main/java/io/evalgate/evaluation/QualityGate.java)。只改 passed 会与重算冲突。连 actual 和 output 都修改，会与签名冲突。把另一条真观测复制过来，尝试号和回执也不同。签名不能保证签名端诚实，观测范围仍需说明。

复盘题：若提交 EXECUTION_ERROR 并夹带一条通过断言，为什么不能让报告展示它？请从 signedMetricsRejectForgedPass 找出拒绝位置，并解释缺证与业务失败的区别。

本轮由 AI 设计、实现、联调并整理证据。用户提出目标、边界与验收要求。尚未记录用户独立复验或口述。
