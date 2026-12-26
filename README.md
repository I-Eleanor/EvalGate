# EvalGate｜AI 应用自动化评测与质量保障平台

[![CI](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml/badge.svg)](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml)

用固定场景比较 AI 应用的基线与候选版本，核对实际业务结果并追溯证据。智扫通、旅游规划助手是首批离线适配示例，不是运行依赖。应用代码、模型和密钥均不随仓库分发。

**会话 04 已接通固定样本。** Java 写 MySQL 发件箱，经 RabbitMQ 下发单场景，独立 Python Worker 认领、评测、暂存并回传。Java 负责重试和终态汇总。默认 Compose 启用调度，单独运行 JAR 默认只规划任务。报告可查询配对结果，门禁和真实费用仍未计算。首次接手请先读 [AGENTS.md](AGENTS.md)、[交接单](docs/HANDOFF.md)、[进度](docs/PROGRESS.md) 和 [路线图](docs/ROADMAP.md)，用 `git status -sb` 与 `git log -1` 核对版本。收到旧 ZIP 时不要覆盖现有工作区。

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
| Web | `npm.cmd --prefix web run dev` | [React 预览](http://127.0.0.1:5173) |

两个端点均应返回 HTTP 200 与 `{"status":"UP"}`。在第四个终端运行 `python deploy/smoke.py` 检查两个响应和 HTML 入口。若 5173 已占用，前端命令末尾加 `-- --port 5174`，检查终端设置 `$env:WEB_PORT='5174'`。各终端按 Ctrl+C 结束。

## 启动方式二 · Docker Compose

仅启动 Java 与 MySQL 可用 `docker compose -f deploy/compose.yaml up -d server`，自动启动专用 MySQL 并等待就绪。此时无队列和消费者，新任务会等待补发，超过批次期限会记缺失。用 `Invoke-RestMethod http://127.0.0.1:8080/api/v1/projects` 查询项目，接口示例见 [API](docs/API.md)。`down` 默认保留数据库卷。

完整启动先完成上述构建，确保 Docker Linux 引擎可访问，且同端口没有本地服务。Compose 只读挂载 server/target/evalgate.jar 与 web/dist，Python 镜像按 uv.lock 构建。宿主端口可通过 JAVA_PORT、ENGINE_PORT、WEB_PORT 覆盖，检查脚本读取相同变量。

```powershell
docker compose -f deploy/compose.yaml up -d --build
python deploy/smoke.py
docker compose -f deploy/compose.yaml down
```

[GitHub Actions](.github/workflows/ci.yml) 在 main 推送及 PR 时执行三端验证、容器启动和 HTTP 检查。仅运行 `config -q` 不能证明容器已启动。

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

[故障复盘](docs/learning/04-queue.md) · [认领与回调](docs/API.md) · [恢复步骤](docs/KNOWN_ISSUES.md)。默认只解析 fixture 目标和离线版本标签。每个实例独占 SQLite 卷，禁止直接 scale 同一服务。固定样本没有共享出站配额，无需 Redis。

## 设计与验收

[总览](docs/01-SUMMARY.md) · [需求](docs/PRD.md) · [架构](docs/ARCHITECTURE.md) · [数据](docs/DATABASE.md) · [协议](docs/API.md) · [验证计划](docs/VALIDATION.md) · [决策](docs/DECISIONS.md) · [风险](docs/KNOWN_ISSUES.md) · [学习档案](docs/INTERVIEW.md)
