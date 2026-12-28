# 10｜如何证明一次工具调用的业务结果

先读[任务 5 的两条记录](../evidence/10-apps.jsonl)。在 received 中找共同的 traceId 和不同的 receipt。对每侧按顺序读 audit.snapshots。第一次写后有一张工单，第二次仍是同一张。候选的 diagnosis 变成 detached。即使 HTTP 成功且重放正确省略凭证，业务断言仍应失败。

## 阅读路线

1. Java 后端。从 [Evidence](../../server/src/main/java/io/evalgate/evaluation/Evidence.java) 找出预期从哪里来、少传一条规则为何不能通过。解释它为何无法代替业务库只读查询。
2. Python 后端。从[接收端](../../deploy/targets/receiver.py)跟到[观测](../../deploy/targets/online.py)。区分请求去重、业务幂等和结果幂等。进程崩溃后去重集合会消失，平台因此禁用外部动作自动重放。
3. AI 应用与 Agent。比较任务 12 和 14 的 draft、liveCounts、fallback、final。前者别名被接受，后者重复名先被过滤，再由降级逻辑换成其他景点。复述只评草案会犯什么错。
4. 测试开发。用[边界用例](../../deploy/targets/test_online.py)说明如何将两个相反的最终输出交给同一份草案，以及为什么缺观测不能填默认值。

## 独立练习

只看任务 6 的候选，回答能否证明工单没有写入、能否再次发送请求、什么证据足以判断用户可见。再对任务 7 和 12 说明为什么传入 ID 字段不同会改变可判断性。把项目对照实验、注入故障和真实线上事故分开讲。

用户确定实验目标、只读约束和复用原测试的要求。AI 主导编码、取证、排障与验证。未记录用户独立复验或面试表现。
