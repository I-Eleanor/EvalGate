# 01｜工程初始化与运行验证

## 本次能验证什么

把构建、进程和业务三个层次分开。构建成功只能说明能产生制品。HTTP 验证进一步检查端口和契约。两个健康端点仅表示各自的进程能响应，不代表队列、模型或将来的 Worker 可用。01 没有接入这些依赖。

| 路径 | 读代码的顺序 | 验证 |
|---|---|---|
| Java | [入口](../../server/src/main/java/io/evalgate/EvalGateApplication.java) → [Actuator 配置](../../server/src/main/resources/application.properties) → [随机端口测试](../../server/src/test/java/io/evalgate/HealthTest.java) | Maven verify，启动打包后的 JAR 请求 /actuator/health |
| Python | [FastAPI](../../engine/evalgate/api.py) → [ASGI 测试](../../engine/tests/test_health.py) | pytest 走进程内传输，再用 Uvicorn 验证真实 HTTP |
| Web | [挂载入口](../../web/src/main.tsx) → [空页面](../../web/src/App.tsx) → [渲染测试](../../web/src/App.test.tsx) | Vitest、TypeScript、Vite 构建和预览入口检查 |
| 部署 | [CI](../../.github/workflows/ci.yml) → [Compose](../../deploy/compose.yaml) → [HTTP 检查](../../deploy/smoke.py) | 服务只绑定本机端口。Compose 使用已验证的 JAR 和 dist，需先构建 |

## 真实故障复盘

第一次 Maven verify 失败。Java 返回 UP 同时包含 groups 字段，列出 liveness 和 readiness。测试预期只有 status。查看 Surefire 的断言差异后，明确关闭 Actuator 探针分组，重新打包。随机端口测试和实际 JAR 请求均通过。后续确有编排探针需求时需要单独定义端点并更新契约测试。

本机 5173 已被使用，保留原进程，改用 5174 做预览和 HTTP 检查。本地 Docker 引擎未连接，配置校验通过。运行证据见[进度](../PROGRESS.md)。

## 理解检查

- 为什么 Java 返回 HTTP 200、状态为 UP，测试仍可能正确失败？返回结构也是跨服务契约的一部分。
- 如果进程内 pytest 通过，Compose 访问失败，从哪里开始？先检查进程监听地址、容器端口映射、构建产物挂载及容器日志。
- 工单重放缺少 access_key 是否失败？重放必须省略。核对业务结果和验证用户持有凭证的查询能力要分组进行，详见[验收设计](../VALIDATION.md)。

用户确认 D01–D16，提出通用性、复用、真实模型对照与重放验收约束。AI 完成工程搭建及本地运行检查。未记录用户独立编码或手动验收。
