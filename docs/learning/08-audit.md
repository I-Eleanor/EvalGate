# 08｜怎样验证一次回归结论

## 独立复核练习

在仓库根目录用 PowerShell 读取历史报告，不需要启动服务。

```powershell
$r = (Get-Content docs/evidence/07-reports.jsonl -Encoding utf8 | ConvertFrom-Json)[2]
$r.task | Select-Object taskId,status,total,executionErrors,verdict
$e = $r.executions | Where-Object role -eq CANDIDATE
$e | Select-Object executionId,finalAttemptId
$e.attempts | Select-Object attemptId,errorCode
```

应看到任务 3 已结束，计划 2，执行异常 1，建议空。候选执行 6 有尝试 6 和 7，最终为 7。对照 [Attempts.report、retry、reconcile](../../server/src/main/java/io/evalgate/evaluation/Attempts.java) 与 [Queries.pairs](../../server/src/main/java/io/evalgate/evaluation/Queries.java)，口述为什么重试不增加分母，为什么 FINISHED 不能放行。

## 真问题与排查

三个版本指纹相同却得到三种结果。先查 [Catalog.publish](../../server/src/main/java/io/evalgate/catalog/Catalog.java) 的哈希输入，接着查 claim，再看 [Worker.run](../../engine/evalgate/worker.py) 如何构造 Scenario。最后在 [trip_fixture](../../engine/evalgate/adapters/trip_fixture.py) 找到按标签选计划的语句。按[审计第 3 节](../AUDIT-08.md)可复现。追问如果只把标签加入哈希，为何仍不能证明 HTTP 服务跑了指定模型？需要实际执行端的版本证据，以及冻结的可比条件。

用户提出独立性和真实性要求。AI 执行源码审计、实验和归档。未记录用户亲自复跑、作答或独立排障。
