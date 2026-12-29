# EvalGate｜AI 应用自动化评测与质量保障平台

[![CI](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml/badge.svg)](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml)

通过受控 HTTP 或固定样本比较 AI 应用的基线与候选版本，核对实际业务结果并追溯证据。智扫通、旅游规划助手是首批隔离测试目标，不是运行依赖。应用代码、模型和密钥均不随仓库分发。

**[08 技术审计与验收基线](docs/AUDIT-08.md) · [第二轮目标](docs/ROUND2.md) · [08–14 路线图](docs/ROADMAP.md) · [当前交接](docs/HANDOFF.md)**。[09 HTTP 接入与实测](docs/HTTP-09.md) · [可复制演示](#受控-http-演示)。**[10 双应用工作台实测与复跑](docs/APPS-10.md)** · [逐次证据](docs/evidence/10-apps.jsonl)。**[11 Flash 真实配对实验](docs/MODEL-11.md)** · [24 次脱敏调用](docs/evidence/11-model.jsonl)。

**[13 受控 HTTP 故障与扩容复验](docs/OBSERVE-13.md)** · [七批对账](docs/evidence/13-fault.jsonl) · [各轮原始数据](docs/evidence/13-perf.jsonl)。根目录执行 `python deploy/check13.py` 离线复算。服务运行时用 `python deploy/observe.py` 检查消费者、积压、死信和暂存，追加任务号查看各代执行。故障与性能驱动仅供全新独占实验项目。

**[12 自动质量门禁与报告](docs/GATE-12.md)** · [Chrome 混合批次](docs/evidence/12-gate.png) · [十批持久化报告](docs/evidence/12-gate.jsonl)。Java 根据最终断言给出 PASS、REVIEW 或 BLOCK，支持从原因直达执行证据，仅提供建议。

**首轮开发已结束。[PRD 逐项验收与演示](docs/ACCEPTANCE.md) · [贡献、简历与模拟面试](docs/learning/07-interview.md)。** 可复现版本差异与业务证据。首轮当时依赖人工判读。平台费用未知。

[查看固定样本报告](docs/evidence/07-report.png) · [定位跨天重复](docs/evidence/07-alias.png) · [区分两次超时与一项异常](docs/evidence/07-timeout.png)

**双应用隔离对照、故障复现和模拟性能实验。** [运行方法与实测数据](docs/SYSTEM_TESTS.md) · [学习档案](docs/learning/06-system.md)。在仓库根目录执行 `python deploy/verify_06.py` 可离线复核。实际应用走独立 Python 测试入口，06 当时未验证真实模型。

**浏览器固定样本。** 在工作台创建任务、跟踪进度、对比版本并查看脱敏断言。[演示步骤](#浏览器固定样本演示) · [验收记录](docs/VALIDATION.md) · [学习档案](docs/learning/05-web.md)。

Java 写 MySQL 发件箱，经 RabbitMQ 下发单场景，独立 Python Worker 认领、评测、暂存并回传。Java 负责重试和终态汇总。默认 Compose 启用调度，单独运行 JAR 默认只规划任务。新任务随终态保存门禁建议，历史 v1 报告不回填。实际费用未知。首次接手请先读 [AGENTS.md](AGENTS.md)、[交接单](docs/HANDOFF.md)、[进度](docs/PROGRESS.md) 和 [路线图](docs/ROADMAP.md)，用 `git status -sb` 与 `git log -1` 核对版本。收到旧 ZIP 时不要覆盖现有工作区。

## 单独复现离线评测

从仓库根目录运行，使用 Python 3.12 和 uv 0.14.0。无需启动 Java、Docker、被测应用或模型。

```powershell
Set-Location engine
uv sync --locked
uv run --frozen pytest -q
uv run --frozen python -m evalgate.samples
Set-Location ..
```

最后一条 Python 命令逐行打印 JSON。16 条样本含 3 条通过、7 条受控业务失败和 6 条执行异常。命令正常结束表示样本运行完成。查看 [原始脱敏结果](docs/evidence/03.jsonl) 与 [判断依据](docs/learning/03-engine.md)。本次未发现或验证真实应用缺陷。

## 构建与测试

准备 JDK 21（JAVA_HOME 指向带 javac 的 JDK）、Python 3.12、uv 0.14.0、Node 24、npm 11 和 Docker Compose。Maven Wrapper 首次自动下载 Maven 3.9.16。Java 测试需要运行中的 Docker Linux 引擎，Testcontainers 会自动创建临时 MySQL 8.4。无需配置测试库或模型密钥。Compose 首次启动前在当前终端设置四个独立随机值，后续复用同一个数据卷时须使用原值。请用本机密码管理器保存，勿提交。以下 PowerShell 命令从仓库根目录依次执行。Linux/macOS 使用 `./mvnw` 和 `npm`。

```powershell
docker version
$env:DB_PASSWORD = [guid]::NewGuid().ToString('N')
$env:DB_ROOT_PASSWORD = [guid]::NewGuid().ToString('N')
$env:MQ_PASSWORD = [guid]::NewGuid().ToString('N')
$env:WORKER_TOKEN = [guid]::NewGuid().ToString('N')
Set-Location server
.\mvnw.cmd -B -ntp verify
Set-Location ../engine
uv sync --locked
uv run --frozen pytest -q
Set-Location ../web
npm.cmd ci
npm.cmd test
npm.cmd run build
Set-Location ..
docker compose -f deploy/compose.yaml config -q
```

如果缺少 uv，可在工具环境使用 `python -m pip install uv==0.14.0`。若 PATH 只有 JRE，请先设置当前会话的 JAVA_HOME 并将其 bin 目录加入 PATH。

## 启动方式一 · 三个本地终端（无队列）

Java 需另备隔离 MySQL 8.4 数据库，设置 DB_URL、DB_USER、DB_PASSWORD，默认地址 127.0.0.1:3306，库名和用户名均为 evalgate，用户需有本库迁移权限。Compose 的 MySQL 仅容器内可访问。每条命令在仓库根目录单独启动。构建产物与 Python 虚拟环境需先按上面步骤生成。

| 组件 | PowerShell | 验证 |
|---|---|---|
| Java | `java -jar server/target/evalgate.jar` | [Actuator](http://127.0.0.1:8080/actuator/health) |
| Python | `uv run --directory engine --frozen uvicorn evalgate.api:app --host 127.0.0.1 --port 8000` | [FastAPI](http://127.0.0.1:8000/health) |
| Web | `npm.cmd --prefix web run dev` | [评测工作台](http://127.0.0.1:5173) |

两个端点均应返回 HTTP 200 与 `{"status":"UP"}`。Vite 将 `/api/v1/` 转发至本机 `JAVA_PORT`（默认 8080）。此模式未启调度，完整演示使用下一节 Compose。在第四个终端运行 `python deploy/smoke.py` 检查两个响应和 HTML 入口。若 5173 已占用，前端命令末尾加 `-- --port 5174`，检查终端设置 `$env:WEB_PORT='5174'`。各终端按 Ctrl+C 结束。

## 启动方式二 · Docker Compose

仅启动 Java 与 MySQL 可用 `docker compose -f deploy/compose.yaml up -d server`，自动启动专用 MySQL 并等待就绪。此时无队列和消费者，新任务会等待补发，超过批次期限会记缺失。用 `Invoke-RestMethod http://127.0.0.1:8080/api/v1/projects` 查询项目，接口示例见 [API](docs/API.md)。`down` 默认保留数据库卷。

完整启动先完成上述构建，确保 Docker Linux 引擎可访问，且同端口没有本地服务。Compose 只读挂载 server/target/evalgate.jar 与 web/dist，Python 镜像按 uv.lock 构建。宿主端口可通过 JAVA_PORT、ENGINE_PORT、WEB_PORT 覆盖，检查脚本读取相同变量。

```powershell
docker compose -f deploy/compose.yaml up -d --build
python deploy/smoke.py
# 保持服务运行，按下一节完成演示。完成后再运行 down。
```

[GitHub Actions](.github/workflows/ci.yml) 在 main 推送及 PR 时执行三端验证、容器启动、HTTP 检查、浏览器演示和队列回归。仅运行 `config -q` 不能证明容器已启动。06 按实测摘要锁定镜像，压测专用覆盖文件不随默认 Compose 启动。多实例请使用[系统实验说明](docs/SYSTEM_TESTS.md)。

## 受控 HTTP 演示

从空库开始。先完成上文三端构建和四个随机环境变量的设置。以下命令代替普通 Compose 启动。两个单位换算服务只在容器网络提供接口，无需其他应用仓库、模型账号或外部数据。

```powershell
$env:COMPOSE_PROJECT_NAME = 'eg09' + [guid]::NewGuid().ToString('N')
$env:EG_TARGET_DEMO = [guid]::NewGuid().ToString('N')
docker compose -f deploy/compose.yaml -f deploy/http.yaml config -q
docker compose -f deploy/compose.yaml -f deploy/http.yaml up -d --build
python deploy/smoke.py
python deploy/verify_http.py
```

脚本自动启动独立 Chrome 上下文，写入 8 批任务并核对目标、队列、MySQL 和幂等回调。只在独占测试栈运行。手动操作时打开[工作台](http://127.0.0.1:5173/)，展开「接入 HTTP 目标」，新建项目，分别选择 stable 和 wrong 并填写不同显示名登记。用例标识 length，输入 `{"cm":100}`，预期 `{"m":1,"exact":true}`。创建用例集，再创建任务。查看证据可见候选 m 实际为 10。其他目标和失败语义见[接入手册](docs/HTTP-09.md)。

在上面的独占栈运行 `python deploy/verify_gate.py` 验证门禁。该脚本另建 10 批任务，暂停消费并缩短一批测试任务的截止时间，验证迟到拒绝、重传与 Java 重启，核对数据库、API 和 Chrome。执行期间请勿提交其他任务。[判定表与复现](docs/GATE-12.md)。

完成后用 `docker compose -f deploy/compose.yaml -f deploy/http.yaml down` 停止。仅当确认项目名与本次临时资源一致且无需保留记录，才追加 `-v --rmi local`。普通 Compose 不加载 HTTP 目标。

## 浏览器固定样本演示

在全新隔离环境中启动上面的完整 Compose，打开 [工作台](http://127.0.0.1:5173/)（自定义端口请替换 5173）。只有手动载入时才写入样本目录。页面只访问 Java 的公开接口。所有版本都是内存替身，不访问真实项目或模型。

1. 点「载入固定样本」。选项目 `eg-trip-v1`、基线 `baseline`、用例集 `itinerary` v1，重复次数 1。每批共 2 个执行单元。选择下表中的候选并点「创建任务」。
2. 在进度页查看通过、业务失败、执行异常和缺失。即使已完成 2/2，仍可能需要等一次服务端汇总。任务结束后自动显示版本对比。门禁只在终态显示，费用未知。
3. 在 `two-days` 行点「查看证据」，核对两侧的最终尝试、断言和事实。展开「任务追踪与复现配置」可查快照。返回工作台切换候选，或从历史打开已有任务。

| 候选 | 可观察结果 |
|---|---|
| `reordered` | PASS · 调换两天的安排，两个版本均通过 |
| `alias` | BLOCK · 仅候选业务失败。规则 `cross_day_duplicates` 预期空数组，实际 `poi-1` 出现在第 1、2 天 |
| `timeout` | REVIEW · 候选两次 TIMEOUT，执行异常只计 1 项。配对无法比较 |

自动演示需要 Google Chrome。Windows 默认使用本机指定的 Chrome 路径，其他安装位置可设置 `CHROME_PATH`。以下命令在根目录运行，写入三批任务。脚本用独立无头窗口并模拟一次 POST 响应丢失，刷新后以同键确认。仅在隔离测试项目中运行。

```powershell
npm.cmd --prefix web run demo
docker compose -f deploy/compose.yaml down
```

修改浏览器协议时运行 `npm.cmd ci --prefix contracts` 和 `npm.cmd --prefix web run generate`，一并提交 [OpenAPI](contracts/browser.yaml) 与 [生成类型](web/src/api.gen.ts)。普通前端构建直接使用已提交的类型。

## 单独验证队列闭环

在仓库根目录先按上方命令完成 Java 构建并设置四个环境变量。下例只启动本阶段需要的服务。使用空闲端口和全新的 Compose 项目名，不复用已有卷。首次启动等待 Java 健康检查返回 UP。脚本会创建测试数据。

```powershell
$env:COMPOSE_PROJECT_NAME = 'eg04' + [guid]::NewGuid().ToString('N')
$env:JAVA_PORT = '28084'
docker compose -f deploy/compose.yaml up -d --build server worker
Invoke-RestMethod "http://127.0.0.1:$env:JAVA_PORT/actuator/health"
python deploy/queue_smoke.py
docker compose -f deploy/compose.yaml down
```

仅在全新、独占的测试项目中可用 `python deploy/queue_smoke.py --interrupt-broker --crash` 替换普通检查。该命令会停启 RabbitMQ 和 Worker、注入重复与非法消息、强制测试进程退出并断言卷内记录和死信数。CI 在隔离环境执行此版本。普通 down 保留卷，重用时保留初始密码。不要对共享项目做故障注入或删除卷。

[故障复盘](docs/learning/04-queue.md) · [认领与回调](docs/API.md) · [恢复步骤](docs/KNOWN_ISSUES.md)。默认只启用 fixture 目标，HTTP 清单由可选覆盖文件启用。每个实例独占 SQLite 卷，禁止直接 scale 同一服务。固定样本没有共享出站配额，无需 Redis。

## 设计与验收

[总览](docs/01-SUMMARY.md) · [需求](docs/PRD.md) · [架构](docs/ARCHITECTURE.md) · [数据](docs/DATABASE.md) · [协议](docs/API.md) · [验证计划](docs/VALIDATION.md) · [决策](docs/DECISIONS.md) · [风险](docs/KNOWN_ISSUES.md) · [学习档案](docs/INTERVIEW.md)
