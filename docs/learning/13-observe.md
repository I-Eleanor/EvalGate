# 13｜为什么两项缺失仍能对账

打开[故障记录](../evidence/13-fault.jsonl)，选任务 2、3、4。先遮住 verdict 和回调列，试着判断哪一批允许重传。再运行 `python deploy/check13.py`。

| 场景 | 可用证据 | 可执行的动作 |
|---|---|---|
| 任务 2 写入后退出 | 尝试 3 已过期，目标账本有一笔，没有暂存 | 查询外部事实，保留缺失和复核。用新操作键会增加一次副作用 |
| 任务 3 确认丢失 | 尝试 5 已提交，本地有原结果 | 查尝试状态并重传原结果。首次 201、重传 200，收件仅一条 |
| 任务 4 旧结果迟到 | 尝试 7 已失效，原结果尚在 | 隔离暂存，测试端验证 409 后核对报告不变。不能补写成功 |

## 排障练习

1. AI 应用与 Agent。假设目标动作变成建单。说明需要什么授权读端、操作键、关联和清理凭据。再说明一次模型请求超时能否认定费用为零。本次没有模型调用。
2. Python 后端。读 [Worker](../../engine/evalgate/worker.py) 和 [Journal](../../engine/evalgate/delivery.py)。标出外部返回、落盘、PUT、ACK、删除之间的中断点。解释为什么预取 2 时暂停 Redis 会看到两个 unacked。
3. Java 后端。沿 [Outbox](../../server/src/main/java/io/evalgate/dispatch/Outbox.java) → [Attempts](../../server/src/main/java/io/evalgate/evaluation/Attempts.java) → [QualityGate](../../server/src/main/java/io/evalgate/evaluation/QualityGate.java) 解释为什么发送 5 次只看到 1 次目标收件，以及为什么最后一项完成后还要等报告。
4. 测试开发。看 [变异测试](../../deploy/test_observe.py)，把同键拒绝改成第二次写入，看看哪条断言会失败。复算 [性能明细](../evidence/13-perf.jsonl)，比较双实例与四实例的排队、令牌等待和有效吞吐。拒绝请求更快结束时，单看完成率有什么问题？

**本次排查**。以畸形消息的属性写入合成标记，旧日志直接输出标记。定位到异常分支读取未校验的 AMQP 属性。修复为仅记录已验证标识，测试同时确认仍有拒收信号。另一次故障验收在对账时缺少查询函数导入，修正后用全新项目重跑，未拼接两次数据。

**口述题**。用 45 秒解释同一批里“消费者为 1、死信为 1、REVIEW 为 1、积压为 0”是否矛盾。给出核实顺序与禁止动作。AI 主导实现与复验，尚未记录用户独立复跑或口述。
