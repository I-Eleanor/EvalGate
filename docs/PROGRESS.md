# 阶段记录

## 00｜已完成

2026-12-25 · main · `b2c2ced`。立项、需求、技术边界、阶段验收、交接与学习档案。文档检查通过，未运行应用测试。

## 01｜已完成

2026-12-25 至 2026-12-26 · main · 工程提交 [b9fabbb](https://github.com/I-Eleanor/EvalGate/commit/b9fabbbcae61dd26b31485d70aefc233064bcfa6)。架构设计 D01–D16 已确认。交接文档提交号用 `git log -1` 核对。保留会话 00 历史，GitHub 初次推送成功。

| 验收项 | 实际验证 | 结果 |
|---|---|---|
| Java | server 下 `.\mvnw.cmd -B -ntp verify` | JDK 21.0.8、Maven 3.9.16、Spring Boot 4.2.0。关闭额外探针分组后测试 1/1 通过，可执行 JAR 打包成功 |
| Python | engine 下 `uv lock --check`、`uv sync --locked`、`uv run --locked pytest -q` | Python 3.12.0、uv 0.14.0、FastAPI 0.168.5、Pydantic 2.14.4、Uvicorn 0.58.0、HTTPX 0.29.0、pytest 9.2.0。测试 1/1 通过 |
| Web | web 下 `npm ci`、`npm test`、`npm run build`、`npm ls --depth=0` | Node 24.13.0、npm 11.6.2、React 19.3.1、TypeScript 7.1.2、Vite 8.4.6、Vitest 5.1.2。测试 1/1、类型检查和构建通过 |
| HTTP | 本地 JAR、Uvicorn 和 Vite preview，WEB_PORT=5174，`python deploy/smoke.py` | 8080 与 8000 均返回 200 和仅含 UP 的 status，5174 HTML 入口通过。未做浏览器视觉验收 |
| Compose | `docker compose -f deploy/compose.yaml config -q` | Compose 5.1.0 配置通过。本机 Docker 引擎管道不可达，未在本机启动容器 |
| GitHub | [Actions 51943540452](https://github.com/I-Eleanor/EvalGate/actions/runs/51943540452) | Linux 三端构建测试、Compose up、HTTP 检查与 down 均通过 |
| 被测应用 | 只读核对两个仓库的测试和智扫通重放路由 | 已修订分组验收，未运行应用测试或模型，无业务检出与性能结论 |

会话 02 待开始。尚无业务表、业务 API、评测引擎、队列接入或模型调用。后续依赖须在对应会话实测。详见[交接单](HANDOFF.md)和[学习档案](INTERVIEW.md)。
