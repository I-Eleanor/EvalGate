# 14｜从干净检出到升级、恢复和清理

[验收报告](DELIVERY-14.md) · [启动说明](../README.md) · [限制](KNOWN_ISSUES.md)。在可信本机使用合成数据。每组独占新项目和端口。故障脚本会停机、退出进程或控制截止，禁止对共享服务执行。

## 环境和构建

实测 Windows、PowerShell 7.7、JDK 21.0.8、Maven Wrapper 3.9.16、Python 3.12.0、uv 0.14.0、Node 24.13.0、npm 11.6.2、Chrome 158.0.8127.108、Docker Desktop Linux Engine 29.10.2、Compose 5.8.1。镜像摘要见 [Compose](../deploy/compose.yaml) 和 [Dockerfile](../engine/Dockerfile)。14 用已核对远程的本地仓库执行 `git clone --no-local` 到空临时目录，HEAD 为 4801487。保留工具、包缓存和镜像层。未复用平台构建、虚拟环境、容器或数据卷。

下例取包含 14 脚本的交付版。保留 Git 历史供旧版演练。运行时建议新开 PowerShell 7.4+ 终端，配置完整 JDK 的 JAVA_HOME、PATH 及必要的 CHROME_PATH。脚本依赖断言，不设 PYTHONOPTIMIZE。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$work = Join-Path $env:TEMP ('eg14-' + [guid]::NewGuid().ToString('N'))
git clone https://github.com/I-Eleanor/EvalGate.git $work
Set-Location $work
git status -sb
git log -1 --oneline
docker version
docker compose version
Push-Location server
.\mvnw.cmd -B -ntp verify
Pop-Location
Push-Location engine
uv sync --locked
uv run --frozen pytest -q
uv run --frozen python -m evalgate.samples
Pop-Location
$py = Join-Path $work 'engine/.venv/Scripts/python.exe'
& $py -m pytest -q deploy/targets/test_online.py deploy/test_model.py deploy/test_observe.py deploy/test_delivery.py
npm.cmd ci --prefix contracts
Push-Location web
npm.cmd ci
npm.cmd run generate
git diff --exit-code -- src/api.gen.ts
npm.cmd test
npm.cmd run build
Pop-Location
```

实测 npm 关闭 audit，用户级 store 警告未影响测试。14 新增四项反例单独执行。首轮另用 `git archive 5f6c952 engine` 解到新目录，在其 engine 下用上述解释器执行 `-m evalgate.samples`，仅去掉每行 durationMs 后 16 行一致。更早的 [03 归档](evidence/03.jsonl)第 13–16 行夹具指纹不同，[05 增加 reordered](https://github.com/I-Eleanor/EvalGate/commit/19a07e0) 后整个 plans 参与摘要。原归档保持原样。

## 离线复核

```powershell
python deploy/verify_06.py
& $py deploy/check_apps.py
& $py deploy/check_model.py
python deploy/check13.py
& $py deploy/check14.py
```

依次核对 06、10、11、13 和本次归档。[11](MODEL-11.md) 的 live 是历史来源，无需密钥，不运行模型驱动。`check14.py` 核对双应用实跑导出并与 09、12 历史字段对照。归档不能证明当前服务状态。

## 分组实跑

在根目录定义以下函数，每次只准备一组。保留当组变量直至清理完毕。不打印凭证。应用组不要沿用 EG_LAB_MANIFEST 或 EG_SERIAL 覆盖。

```powershell
function Initialize-EvalGateLab([int]$Port) {
    $env:COMPOSE_PROJECT_NAME = 'eg14' + [guid]::NewGuid().ToString('N')
    foreach ($key in 'DB_PASSWORD','DB_ROOT_PASSWORD','MQ_PASSWORD','WORKER_TOKEN') {
        Set-Item "Env:$key" ([guid]::NewGuid().ToString('N'))
    }
    $env:JAVA_PORT = "$Port"
    $env:ENGINE_PORT = "$($Port+1)"
    $env:WEB_PORT = "$($Port+2)"
    $env:COMPOSE_PROJECT_NAME
}
$base = @('compose','-f','deploy/compose.yaml')
```

选一行执行“准备”，再运行下方公共启动段，最后执行该行右列并按文末清理。各组编号从各自空库开始。

| 组 | 准备 | 启动后命令 |
|---|---|---|
| default | `$project=Initialize-EvalGateLab 29511`，`$stack=$base` | `npm.cmd --prefix web run demo`，`python deploy/queue_smoke.py --interrupt-broker --crash`，`python deploy/observe.py 3` |
| http | `$project=Initialize-EvalGateLab 29521`，`$env:EG_TARGET_DEMO=[guid]::NewGuid().ToString('N')`，`$stack=$base+@('-f','deploy/http.yaml')` | `python deploy/verify_http.py`，`python deploy/observe.py 2`，可追加分页检查 |
| apps | `$project=Initialize-EvalGateLab 29531`，`$env:EG_TARGET_APPS=[guid]::NewGuid().ToString('N')`，`$stack=$base+@('-f','deploy/apps.yaml')` | 执行下方双应用步骤，仅此组需要额外应用环境 |
| gate | `$project=Initialize-EvalGateLab 29541`，`$env:EG_TARGET_DEMO=[guid]::NewGuid().ToString('N')`，`$stack=$base+@('-f','deploy/http.yaml')` | `python deploy/verify_gate.py`。可先将 GATE_SCREENSHOT 设为临时 PNG 路径 |

```powershell
docker @stack config -q
docker @stack up -d --build
python deploy/smoke.py
$api = "http://127.0.0.1:$env:JAVA_PORT/api/v1"
if ((Invoke-RestMethod "$api/projects").items.Count) { throw '预期空库' }
# 在此执行右列命令，再清理
```

手工演示按 [README](../README.md#受控-http-演示)，不要在自动化项目中抢先建任务。http 第 9 批使用批量 API 登记 12 个关键场景，每个重复 10 次。以下仅用于独立换算栈。

```powershell
Push-Location deploy
$id = @'
from verify_gate import case, catalog, submit, wait_report
p = catalog("http-v1", ["stable", "correct"])
task = submit(p, "pages", [case("cm"+str(n), 100*n, n) for n in range(1,13)],
              candidate="correct", repeats=10)
print(wait_report(task)["task"]["taskId"])
'@ | python -
Pop-Location
node web/pages-demo.mjs $id
```

Chrome 只读检查两个 API 分页、120 个场景和重复号组合、240 个不同执行、末页最终尝试。JS 堆为首行出现后的单次 CDP 采样。

双应用按[应用手册](APPS-10.md)使用已准备的固定提交实验环境，或按[准备方法](SYSTEM_TESTS.md#两个应用怎样复跑)另建 `$lab`。14 复用 695d69d、cdeb266 的独立实验解释器。每次操作重新 git archive 并创建独立进程、临时目录和业务数据。未修改原仓库，未重跑 06 两份上游测试文件。

```powershell
$out = Join-Path $env:TEMP ($project + '-apps.jsonl')
& $py deploy/verify_apps.py $lab > $out
& $py deploy/check_apps.py $out
& $py deploy/targets/run.py $lab
```

若要保留双应用导出，确认脱敏后另存，核对后清理本次临时文件。最后一条是 06 独立驱动，不经 Java。记录不与 10 合并。13 故障和性能采用归档复核，另有[独占复跑说明](OBSERVE-13.md#怎样复现)。

## V2 升级与独立恢复

仅演练已收尾的合成数据。保留本次项目名、凭证、MySQL 和消息卷。先按本文构建当前版、定义函数。禁止混跑两版写端。

```powershell
$old = "$work-old"
git worktree add --detach $old 3203a77
$project = Initialize-EvalGateLab 29551
$stack = $base
$backup = Join-Path $env:TEMP ($project + '-v2.sql')
Push-Location "$old/server"
.\mvnw.cmd -B -ntp -DskipTests package
Pop-Location
Push-Location $old
docker @stack up -d --build server worker
python -c "from deploy.smoke import check; check('29551','/actuator/health')"
python deploy/queue_smoke.py
# 两批 FINISHED，先保留旧报告并核实无在途任务
docker @stack stop worker server
docker @stack exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump --single-transaction --no-tablespaces --set-gtid-purged=OFF -uevalgate evalgate' > $backup
Pop-Location
docker @stack up -d --build server engine web
python deploy/smoke.py
docker @stack logs server | Select-String 'Migrating schema|Successfully applied'
node web/gate-demo.mjs legacy 1 2
docker @stack up -d --build worker
python deploy/queue_smoke.py
docker @stack restart server
python deploy/smoke.py
node web/gate-demo.mjs legacy 1 2
```

[摘要](evidence/14/upgrade.json)列出 13 个 GET 路径。创建旧任务后、升级后、重启后、另库还原后按 paths 顺序从 `/api/v1/` 取 JSON。升级后新增 task.gateScope 和 pair.gate 须为 null，确认后只移除这两项。重启前新增项目 2，核实后仅从旧数据对比中移除该项目。对对象数组用 `json.dumps(data,sort_keys=True,separators=(',',':'))` 的 UTF-8 字节计算 SHA-256，四次相同。旧任务、执行、尝试、版本、套件和报告原字段保留。V1/V2 迁移和 execution.v1 样例未改。未验证所有第三方严格解码器或在途旧消息。

按文末清理本次升级栈后再切换变量。保留 $backup 路径和 $old 目录至恢复验收结束。以下使用另一个全新项目，仅启动 V2 空库和匹配旧服务。禁止向 V3 库覆盖。PowerShell 7.4+ 原生输出重定向保留字节。

```powershell
$project = Initialize-EvalGateLab 29561
Push-Location $old
docker @stack up -d --wait mysql
@'
import subprocess, sys
with open(sys.argv[1], "rb") as source:
    subprocess.run(["docker","compose","-f","deploy/compose.yaml","exec","-T","mysql",
                    "sh","-c",'MYSQL_PWD="$MYSQL_PASSWORD" mysql -uevalgate evalgate'],
                   stdin=source, check=True)
'@ | python - $backup
docker @stack up -d server
python -c "from deploy.smoke import check; check('29561','/actuator/health')"
Invoke-RestMethod http://127.0.0.1:29561/api/v1/tasks/2/report
# 在旧目录按下节清理恢复栈，再 Pop-Location
```

恢复栈未消费消息。实际恢复还需同一时间点的消息状态、各实例暂存卷、配置及凭证，先核对副作用。备份之后的新写入不在旧快照中。临时 SQL 不进仓库，核对完仅删除本次备份，用 `git worktree remove $old` 收回旧检出。

## 每组清理

核实项目名、挂载来源、有效结果数和副作用。消费栈跑 `python deploy/observe.py`。默认故障栈的 1 条预期死信已留证。若有未知缺失、未确认消息或 REVIEW 暂存，保留原卷并按[排障说明](KNOWN_ISSUES.md)核对。确认仅销毁本次一次性项目后，在对应目录执行。

```powershell
if ($project -notmatch '^eg14[0-9a-f]{32}$' -or $project -ne $env:COMPOSE_PROJECT_NAME) { throw '项目不符' }
docker @stack ps -a
docker @stack down -v --rmi local
$label = "label=com.docker.compose.project=$project"
docker ps -aq --filter $label
docker volume ls -q --filter $label
docker network ls -q --filter $label
```

最后三条应无输出。保留数据用普通 down 并保存原凭证。不要全局清理。完成后关闭实验终端，清除其中的临时环境变量。标记检查只记录命中数，覆盖运行容器日志、业务库导出、存在时的 Worker 暂存、导出文件及 09/10 的消息副本。宿主内存、所有编码变体和外部网络未审计。
