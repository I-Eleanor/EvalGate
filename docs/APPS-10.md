# 10｜从工作台到两套真实应用的隔离实验

[逐执行证据](evidence/10-apps.jsonl) · [Chrome](../web/apps-demo.mjs) · [链路核对](../deploy/verify_apps.py) · [应用侧取证](../deploy/targets/online.py) · [归档复算](../deploy/check_apps.py)

## 怎样复跑

Windows、Python 3.12、Chrome、Docker Linux。先按 [README](../README.md#构建与测试) 构建三端、设置四个独立的临时密码或令牌，再按[系统测试](SYSTEM_TESTS.md#两个应用怎样复跑) 用 prepare.py 准备新目录 $lab。也可复用已有两套固定提交的实验虚拟环境。原项目工作区不参与执行。确认端口空闲，仓库根目录执行。PowerShell 7.4 以上使用原生输出重定向。

```powershell
$env:COMPOSE_PROJECT_NAME = 'eg10' + [guid]::NewGuid().ToString('N')
$env:EG_TARGET_APPS = [guid]::NewGuid().ToString('N')
$env:JAVA_PORT='29161'
$env:ENGINE_PORT='29162'
$env:WEB_PORT='29163'
$stack = @('compose','-f','deploy/compose.yaml','-f','deploy/apps.yaml')
$py = 'engine/.venv/Scripts/python.exe'
docker @stack up -d --build
if ($LASTEXITCODE) { throw '启动失败' }
& $py deploy/smoke.py
if ($LASTEXITCODE) { throw '服务不可用' }
$result = Join-Path $env:TEMP ($env:COMPOSE_PROJECT_NAME+'.jsonl')
& $py deploy/verify_apps.py $lab > $result
if ($LASTEXITCODE) { throw '核实收件与已创建任务，不合并部分记录' }
& $py deploy/check_apps.py $result
if ($LASTEXITCODE) { throw '证据与对照不符' }
docker @stack ps
```

只对本次独占项目执行 `docker @stack down -v --rmi local`。按项目标签检查容器、网络及卷。保留脱敏结果和准备目录供复跑。仅用 `& $py deploy/check_apps.py` 会读取仓库归档。CI 复核归档和边界测试，不运行两套应用。

## 一条记录怎样形成

1. [清单](../deploy/apps.json)绑定提交短号和条件，部署超时 10 秒。Chrome 在工作台按输入创建四个项目，逐个登记基线和候选，创建用例，选择配对并提交。两侧相同输入参数，目标引用选择受控条件。每个候选有独立基线，重复基线不作为新增发现。
2. Java 发件箱 → RabbitMQ → Worker → [HTTP 接收端](../deploy/targets/receiver.py)。预热阶段仅解包和初始化。服务用私有管道转发收件，驱动核对 deployment 与 input 才执行。每个操作独立 git archive、进程、HOME、临时库，使用受限环境和 Python 联网限制。应用没有平台凭证。操作结束退出进程，确认整个临时目录消失才记 cleaned。
3. 从 Chrome 展开两侧断言，逐格核对尝试 API、错误码与页面汇总。核对临时 RabbitMQ 绑定收到的消息 ID 和追踪 ID、MySQL 已发事件与唯一最终尝试、HTTP 实际收件和页面操作键。重传同一结果 PUT。对已处理键做两次拒绝探测，错误凭证 403、合法凭证重复键 409，均不进入应用。接收端内存去重仅在进程存活时有效。明细按 taskId 和 received.traceId 查询，pageCounts 依次为通过、业务失败、执行异常、缺失。
4. 数据源分离。平台只对输入和预期标量做相等校验，独立观测留在 audit，reply 为返回给 Worker 的结果部分。目标服务与驱动属于同一受信实验环境，不提供第三方防篡改证明。未用历史结果生成响应。

## A6 工单

固定 695d69d，合成三轮状态，经真实诊断存储、ASGI 路由、幂等处理和 SQLite。只读连接 mode=ro 按用户和会话取写前、首次写后、重放后三份快照。先确认新增，再用相同消息键重放。对照票号、初始诊断和最终记录。只读可见和用户查询分别报告。

- visible 用首次凭证查询一次，仅子进程内存持有。复用原 test_idempotent_retry_does_not_duplicate_or_leak_key 的断言，将两次实际响应和同一数据库交给它，替换其建数和请求入口，不再次写库。
- lost 在 201 后丢弃响应，不取凭证，用户查询 unverified。原单例必须读取首次响应，此组没有同条件原单例，originalVisibleTest 为 null。重放应完全省略 access_key。丢包组的通过范围只含已核验契约。
- wrong-link 在重放响应生成后改动本次临时库的关联，响应仍声称关联成功。no-reader 在首次写后撤掉观测，停止业务重放，无法确认最终工单状态。

## A7 行程

固定 cdeb266，南京两日，固定日期 2026-12-27，沿用[十组历史条件的数据](../deploy/targets/run.py)。模拟规划模型、候选、天气、路线及地图查询，图内重试 0。原 TripFactValidator 直接检查同一份草案，原 FakePlanner 加 run_graph 记录解析后数量和降级。另用相同输入执行真实 MultiAgentTripPlanner 组装和降级。投影 final_plan.days 的 name 和 poi_id，经管道外独立目录核验。只在 ID 与名称匹配或名称唯一时解析。两天实体交集按 ID 计数，poi1_days1_2 等标量定位实体和日期。未取得最终输出或映射歧义均不通过。

original 完整保留历史 id 字段。mapped 仅对已知 id 的地点加同值 poi_id，适配应用交付模型。两组内部的原检查和真实工作流收到相同编码。audit.draft 是语义输入投影，graphCounts 和 liveCounts 分别是两次图执行解析后的数量。fallback 标注实际降级来源，final 只来自真正的最终对象。超时组无模型草案，即使降级交付仍记 TIMEOUT。

## 2026-12-28 Windows Chrome 验收

两个独占栈各自编号。下表仅指双应用栈。任务 1–3 用于排查证据抽屉遮住返回链接与浏览器退出等待，改为按项目哈希地址返回，最后一批直接退出。验收使用全新项目和操作键。

|任务|条件|基线 / 候选|关键观测|
|---|---|---|---|
|4|visible|通过 / 业务失败|原可见断言两侧均通过。用户查询均可见。独立快照发现候选关联变为 detached|
|5|lost|通过 / 业务失败|两侧工单数 0→1→1，票号不变，重放省略凭证。候选同类断链。用户查询未验证|
|6|lost 无读端|通过 / 缺证|候选只取得写前快照，首次提交后停止|
|7、12|别名|缺证 / 缺证，随后通过 / 业务失败|12 的最终 Harbour 和 Old Port 分属两天，均为 poi-1，原校验未报重复|
|8、13|同名不同 ID|缺证 / 通过，随后双通过|原校验把两处 Museum 算重复。图解析后 2+1，降级交付 2+2|
|9、14|同名同 ID|缺证 / 通过，随后双通过|草案有重复，图也走降级。最终无跨天重复|
|10、15|歧义|缺证 / 缺证，随后通过 / 缺证|10 先停在首日 Museum，15 停在第二天 Exhibit，缺 ID 且均有两个候选|
|11、16|上游超时|缺证 / 超时，随后通过 / 超时|模拟 TimeoutError，候选降级输出可映射，仍是执行异常|

行程每行先列 original 后列 mapped。所有 original 基线均因首日 Museum 缺少可用 ID 而无法判断。降级使用 amap_candidates，最终两天分别为 Exhibit、Gallery 和 Garden、Harbour。未验证两个同名地点都保留在最终输出的应用路径。原图已过滤同名项，独立规则的同名异 ID 正例另见引擎测试。

**检出、遗漏和误报**

- 相对原可见测试，增加一类受控断链检出。丢包组没有可比的原单例，不重复计数。智扫通未发现真实发布缺陷。
- 相对原草案名称检查和图校验，任务 12 新确认一次最终跨天别名冲突。任务 7 同样存在可从唯一别名识别的冲突，但完整性规则先因另一地点歧义停止，未报业务失败。保留为漏检，不把缺证当通过。原名称检查对同名异 ID 草案误报，对同名同 ID 草案命中。两者都不能据此断言最终重复。
- 相对 06 没有新增故障类型。新增价值是发现历史草案结论不能直接沿用到交付对象，并验证缺证处置。按这批可判定的最终观测，未发现平台业务失败误报，不能推算普遍准确率。每个应用只有一个提交，别名、超时、凭证丢失和断链都来自实验条件。没有两版真实发布对照。

共 13 批，26 条有效执行，12 通过、3 业务失败、11 执行异常、0 缺失。26 条独立消息副本、HTTP 收件和最终结果对应，26 次重传 200。重传后另查 MySQL 仍为 26 条，Worker 日志含 32 个出站 POST，其中调试 6 个。每条记录的 403/409 均已核对。抽查浏览器 API、消息、服务日志、库导出、暂存库及归档没有发现测试认证标记。两个项目清理后按标签查询容器、网络与卷均无残留。
