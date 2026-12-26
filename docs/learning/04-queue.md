# 04｜为什么同一个结果可以提交两次

## 从一次进程退出读懂链路

在[容器验收](https://github.com/I-Eleanor/EvalGate/actions/runs/51969726921)中，测试 Worker 收到 Java 的 201 后立即退出。此时 Java 已提交事务，SQLite 仍有一行，原消息也未确认。重启时 Java 返回 REPORTED，Worker 原样 PUT，Java 比较同一尝试的摘要后返回 200。旧连接的投递标签已失效，重新收到消息时按当前状态跳过。任务 4 最终只有两条 REPORTED，各对应一个版本。

| 要回答的问题 | 看哪个标识 | 读哪段代码 |
|---|---|---|
| 同一次投递为何可能再次出现 | messageId | [Publisher.publish](../../server/src/main/java/io/evalgate/dispatch/Publisher.java) 等发布确认，进程退出会错过标记 SENT |
| 谁能开始执行 | executionId、generation、claimId | [Attempts.claim](../../server/src/main/java/io/evalgate/evaluation/Attempts.java) 先锁执行行，同一请求重试取回原尝试，竞争者收到 BUSY |
| 哪次结果有效 | attemptId、final_attempt_id | 同文件 report 先验证归属和已存摘要，再检查新结果的租约。旧结果不能覆盖新结论 |
| 机器重启后从哪里恢复 | attemptId、原始回传字节 | [Journal](../../engine/evalgate/delivery.py) 先持久化，再回传。崩溃测试见 [crash_worker.py](../../deploy/crash_worker.py) |

## 排障练习

从任务页对应的 API 查历史。若同一个 Execution 有两个尝试，先读 attemptNo、status 和 errorCode。两次 TIMEOUT 表示首次技术异常后允许再试一次。EXPIRED 后 REPORTED 表示租约到期后由新一代完成。一次业务失败直接终结。不要用尝试条数计算通过率。

如果状态长时间停在 PENDING，先查发件箱有没有发送确认，再查消费者与死信。RUNNING 则先查租约、Worker 日志与 SQLite。看到 409 要检查错误码，STALE_ATTEMPT 代表迟到，RESULT_CONFLICT 代表同一尝试内容不一致。两者都不能覆盖有效结果。[复现与处理](../KNOWN_ISSUES.md)

## 常见追问

- **能保证工单只创建一次吗？** 平台能限制哪份结果生效。外部已写入、Worker 尚未落盘时，平台可能没有证据。此时需要业务幂等键和授权核对，不确定时禁止重建。
- **为什么 prefetch 和信号量都设为 2？** 前者限制未确认消息，后者限制进程内同时处理的场景。一个场景可能发出多次请求，两个槽位不能推导出每秒速率。当前数字是固定样本的起点。
- **为什么没启 Redis？** 当前没有共享上游配额。将来多个实例争用同一账号时，才需要在每次直接出站前共享令牌桶。限流失败要暂停受限请求。应用内部的模型调用仍由应用自己控制。

## 参与分工

AI 实现、执行测试并整理记录。用户已确认 D01–D16。建议用户亲自从 [Worker.run](../../engine/evalgate/worker.py) 追到 report，解释如果先拒绝过期尝试、再检查已存摘要，为什么可能误报一次已经成功的提交。此练习尚未记录为用户完成。
