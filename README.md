# EvalGate｜AI 应用自动化评测与质量保障平台

[![CI](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml/badge.svg)](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml)

用固定场景比较 AI 应用的基线与候选版本，核对实际业务结果并追溯证据。智扫通、旅游规划助手是首批计划接入的示例，不是运行依赖。应用代码、模型和密钥均不随仓库分发。

**当前为会话 01 的工程骨架。** 只有两个健康端点、React 预览页、构建和持续集成。未实现评测、数据库、调度与门禁。首次接手请先读 [AGENTS.md](AGENTS.md)、[交接单](docs/HANDOFF.md)、[进度](docs/PROGRESS.md) 和 [路线图](docs/ROADMAP.md)，用 `git status -sb` 与 `git log -1` 核对版本。收到旧 ZIP 时不要覆盖现有工作区。

## 构建与测试

准备 JDK 21（JAVA_HOME 指向带 javac 的 JDK）、Python 3.12、uv 0.14.0、Node 24、npm 11 和 Docker Compose。Maven Wrapper 首次自动下载 Maven 3.9.16。无需 MySQL、消息队列或模型密钥。以下 PowerShell 命令从仓库根目录依次执行。Linux/macOS 使用 `./mvnw` 和 `npm`。

```powershell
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

## 启动方式一 · 三个本地终端

每条命令在仓库根目录单独启动。构建产物与 Python 虚拟环境需先按上面步骤生成。

| 组件 | PowerShell | 验证 |
|---|---|---|
| Java | `java -jar server/target/evalgate.jar` | [Actuator](http://127.0.0.1:8080/actuator/health) |
| Python | `uv run --directory engine --frozen uvicorn evalgate.api:app --host 127.0.0.1 --port 8000` | [FastAPI](http://127.0.0.1:8000/health) |
| Web | `npm.cmd --prefix web run dev` | [React 预览](http://127.0.0.1:5173) |

两个端点均应返回 HTTP 200 与 `{"status":"UP"}`。在第四个终端运行 `python deploy/smoke.py` 检查两个响应和 HTML 入口。若 5173 已占用，前端命令末尾加 `-- --port 5174`，检查终端设置 `$env:WEB_PORT='5174'`。各终端按 Ctrl+C 结束。

## 启动方式二 · Docker Compose

先完成上述构建，确保 Docker Linux 引擎可访问，且同端口没有本地服务。Compose 只读挂载 server/target/evalgate.jar 与 web/dist，Python 镜像按 uv.lock 构建。宿主端口可通过 JAVA_PORT、ENGINE_PORT、WEB_PORT 覆盖，检查脚本读取相同变量。

```powershell
docker compose -f deploy/compose.yaml up -d --build
python deploy/smoke.py
docker compose -f deploy/compose.yaml down
```

[GitHub Actions](.github/workflows/ci.yml) 在 main 推送及 PR 时执行三端验证、容器启动和 HTTP 检查。仅运行 `config -q` 不能证明容器已启动。

## 设计与验收

[总览](docs/01-SUMMARY.md) · [需求](docs/PRD.md) · [架构](docs/ARCHITECTURE.md) · [数据](docs/DATABASE.md) · [协议](docs/API.md) · [验证计划](docs/VALIDATION.md) · [决策](docs/DECISIONS.md) · [风险](docs/KNOWN_ISSUES.md) · [学习档案](docs/INTERVIEW.md)
