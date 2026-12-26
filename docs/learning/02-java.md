# 02｜一条任务如何抵抗重复提交

## 从请求读到数据库

先看 [ApiTest.concurrentSubmission](../../server/src/test/java/io/evalgate/evaluation/ApiTest.java)，再读 [TaskService.submit](../../server/src/main/java/io/evalgate/evaluation/TaskService.java)、[TaskMapper](../../server/src/main/java/io/evalgate/evaluation/TaskMapper.java) 和 [V1](../../server/src/main/resources/db/migration/V1__catalog_and_evaluation.sql)。Java 的 record 把字段组成一条数据，@RequestBody 把 JSON 转成它，@Valid 检查字段约束。Mapper 的占位符把值绑定到 SQL，TransactionTemplate.execute 包围需要一起成功或一起撤销的写入。

1. 浏览器超时后可能不知道上次提交有没有成功。一次意图使用同一键，主动再跑换键。服务端把请求解析为四个类型明确的字段再计算摘要，换 JSON 字段顺序仍能识别重试。
2. 请求 A、B 都可能先读到空。UNIQUE(project_id, request_key) 让 MySQL 决定谁能写入。另一方退出失败事务后重新查获胜记录，摘要相同返回当前状态，不同返回 409。只在 Java 进程里加锁无法覆盖多实例。预查只节省重复请求的写入开销。
3. 任务、分批写入的 Execution 和同步事件监听共享一个事务。测试替身在同一事务内数到 252 行后抛异常，外部再查没有新增行，同键能重试。自增主键有空洞很正常，不用最大 ID 代替数量。
4. [Lifecycle](../../server/src/main/java/io/evalgate/evaluation/Lifecycle.java) 检查条件更新影响的行数。更新 0 行意味着条件不成立。完成整批前还要验证有效终态数等于计划数。单个执行即使尝试两次也只占一份分母。
5. [查询](../../server/src/main/java/io/evalgate/evaluation/Queries.java) 按执行统计，再单独读尝试历史。报告以 case_item_id 和 repeat_no 配对。费用为空表示未知。任务结束与门禁通过分开判断。

## 真实排障与复验

分页第一次返回 500。日志指向 MyBatis 找不到 Window 的 fetch 属性。record 的访问器采用字段同名方法，把 getFetch() 改为 fetch()，再验证第一页、下一页和 limit 越界。重跑方式为启动 Docker 后在 server 运行 `.\mvnw.cmd -B -ntp clean verify`。结果见[进度](../PROGRESS.md)。

## 口述检查

- 为什么先查再插仍需唯一约束？画出两次查询都早于第一次提交的时序。
- 为什么 1 个场景、2 个角色、3 次重复只得到 6 个执行单元？如果一次技术重试成功，哪张表会多一行？
- 若监听器在事务内调用远程服务，回滚数据库能撤销外部副作用吗？本阶段只用测试替身，后续持久化投递另行验证。

用户确认 D01–D16、阶段范围和验收要求。AI 编写代码、测试、排障并运行验证。尚未记录用户独立复验。测试替身只模拟固定结果，不能证明模型、队列或真实应用表现。
