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

01 结束时仅有骨架，未开发业务。

## 02｜已完成

2026-12-26 · main · [代码 2a6d529](https://github.com/I-Eleanor/EvalGate/commit/2a6d5294c3ecc902e967662e02d143213ca16be7) · [GitHub Actions 51963742718](https://github.com/I-Eleanor/EvalGate/actions/runs/51963742718) 三端测试、构建、Compose 启动和 HTTP 检查通过。

| 验收项 | 实际验证与结果 |
|---|---|
| 数据库 | JDK 21.0.8，server 下 `.\mvnw.cmd -B -ntp clean verify` 9 项全过，无跳过，JAR 打包成功。Testcontainers 启动 MySQL 8.4，Flyway V1 空库创建 8 张业务表 |
| 目录 | 真实 HTTP 验证项目、版本、场景、分页、敏感字段拒绝、重复场景回滚和版本归属 |
| 幂等 | 12 个并发 POST 返回 1 次 202 和 11 次 200，唯一任务、6 个独立执行单元。内容变化 409，字段换序重用，项目与大小写隔离 |
| 事务与状态 | 同步测试监听器观察到两批共 252 行后抛错，任务与执行全部回滚，同键重试成功。拒绝提前结束、重复启动、跨执行绑定及终态回写 |
| 结果 | 固定替身验证尝试历史、异常、脱敏证据、未知费用、配对和重试不扩大分母。运行中报告 409 |
| 部署 | 独立 Compose 项目执行 config -q、up -d server，28082 端口创建项目，restart server 后仍可读，down -v 清理本次临时资源。Docker Desktop 已恢复关闭 |

02 结束时 03 待开始。未运行真实应用或模型，队列、回调、门禁和前端业务未实现。详见[交接单](HANDOFF.md)和[学习档案](INTERVIEW.md)。

## 03｜已完成

2026-12-26 · main · 基线 5dbaad7 · [代码 62593a2](https://github.com/I-Eleanor/EvalGate/commit/62593a264dc8f1bf3051a2e401ffad306009223a) · [GitHub Actions 51967567828](https://github.com/I-Eleanor/EvalGate/actions/runs/51967567828) 三端测试构建、Compose 启动与 HTTP 检查通过。

| 验收项 | 实际验证与结果 |
|---|---|
| 环境 | Windows、Python 3.12.0、uv 0.14.0。在 engine 运行 `uv lock --check`、`uv sync --locked` 通过，依赖未变 |
| 测试 | `uv run --frozen pytest -q` 39 项全过。独立复跑只读中断与未写入两项通过。覆盖第三适配器、截止、取消、无断言、未知配置、异常与证据脱敏 |
| 工单 | 首次可见与丢包两组，分别验证正常、重复建单、关联错误、凭证泄露、无只读能力和超时。验证相同请求重放，丢包组不调用用户查询 |
| 行程 | 同名不同实体通过，同 ID 跨天别名触发业务失败，无法唯一映射和超时记执行异常 |
| 留证 | `uv run --frozen python -m evalgate.samples` 串行运行，3 条 PASS、7 条 BUSINESS_FAIL、6 条 EXECUTION_ERROR。[16 行脱敏记录](evidence/03.jsonl) 去掉 durationMs 复跑逐行一致 |

仅使用模拟故障，未运行真实应用、原有检查对照、模型和性能实验。04 待开始。见[学习档案](learning/03-engine.md)和[交接单](HANDOFF.md)。

## 04｜已完成

2026-12-26 · main · 基线 67d475f · [代码 da54c85](https://github.com/I-Eleanor/EvalGate/commit/da54c850c1cc5fa5c30b07a27b48feb7e7287f86) · [Actions 51969993572](https://github.com/I-Eleanor/EvalGate/actions/runs/51969993572) 成功 · [脱敏日志摘录](evidence/04.txt)。

| 环境 | 命令和实际结果 |
|---|---|
| 本机 Windows | server 下 `.\mvnw.cmd -B -ntp clean test-compile` 成功。engine 下 `uv lock --check`、`uv sync --locked`、`uv run --frozen pytest -q` 成功，48 项通过。Compose config -q 通过。Docker Desktop 启动失败，未在本机启动容器 |
| Linux CI | JDK 21、Python 3.12。server 下 `./mvnw -B -ntp verify` 使用 Testcontainers MySQL 8.4，12 项全过无跳过。Python 48 项通过，既有 Web 回归和健康检查通过 |
| 消息与恢复 | `docker compose -f deploy/compose.yaml up -d --build` 后运行 `python deploy/queue_smoke.py --interrupt-broker --crash`。停队列提交、恢复补发、重复投递、死信、技术重试、三处进程中断与卷清理均通过。冲突和迟到由 Java 数据库测试验证 |

[验收明细](VALIDATION.md) · [学习档案](learning/04-queue.md) · [交接](HANDOFF.md)。仅验证固定样本，未接入真实应用和模型，未做 Redis 限流实验或正式压测。05 待开始。

## 05｜已完成

2026-12-27 · main · 基线 8bd5ee0 · [前端 19a07e0](https://github.com/I-Eleanor/EvalGate/commit/19a07e0) · [联调修正 b416fce](https://github.com/I-Eleanor/EvalGate/commit/b416fce) · [Actions 52046082444](https://github.com/I-Eleanor/EvalGate/actions/runs/52046082444) 成功。

| 验收 | 实际命令和结果 |
|---|---|
| 构建与协议 | web 下 `npm ci --prefix ../contracts`、`npm ci`、`npm run generate`、`git diff --exit-code -- src/api.gen.ts`、`npm test`、`npm run build`、`npm ls --depth=0` 成功。类型无漂移，11 项全过 |
| Windows | engine 下 `uv lock --check`、`uv sync --locked`、`uv run --frozen pytest -q` 成功，49 项通过。Compose config -q 成功。Docker Desktop 未能启动。Chrome 158 使用临时 API 替身跑三组页面流程，另模拟隐藏与恢复、503 保留上次读数和退避 |
| Linux CI | Java `./mvnw -B -ntp verify` 12 项通过，Python 49 项、Web 11 项通过。Compose up、`python deploy/smoke.py`、`npm --prefix web run demo`、`python deploy/queue_smoke.py --interrupt-broker --crash`、down 全部通过 |
| 浏览器 | Chrome 通过 nginx 与 Java、MySQL、RabbitMQ、Worker 联调。同键确认 202 → 200，三批任务分别为均通过、新增业务失败、执行异常。断言实际值及历史尝试见[脱敏记录](evidence/05.txt) |

[演示步骤](../README.md#浏览器固定样本演示) · [验证](VALIDATION.md) · [学习档案](learning/05-web.md) · [交接](HANDOFF.md)。未调用真实模型，未接入实际应用、正式部署或压测。06 待开始。

## 06｜已完成

2026-12-27 · main · 基线 89e6814。系统测试、部署与性能。

[实验提交 f0bd7e9](https://github.com/I-Eleanor/EvalGate/commit/f0bd7e9e312c602695164d1306f00aaf067e72e6) · [Actions 52102705248](https://github.com/I-Eleanor/EvalGate/actions/runs/52102705248) · [逐项结果、版本、口径和复现命令](SYSTEM_TESTS.md) · [学习档案](learning/06-system.md)。

| 范围 | 实际验收 |
|---|---|
| 本机 | Desktop 备份失效套接字后启动，普通重启复发，本机辅助脚本重启与容器 Java 检查通过。Hub 分类接口 502。未重置数据。server 下 mvnw.cmd -B -ntp clean verify 12 通过。engine 下 uv lock --check、uv sync --locked、uv run --frozen pytest -q 50 通过。Web 与协议 npm ci、generate、类型比对、11 项测试和构建通过 |
| 两次部署 | 两组新凭证和项目，Compose config -q、up -d --build、python deploy/smoke.py 通过。第一套 Chrome 三批演示与队列故障注入通过，第二套锁定摘要后普通队列脚本通过。核对后 down -v 仅清理本次资源，保留 Desktop 后台 |
| 应用接入 | 两个固定提交各独立环境，原测试 10、94 通过。deploy/targets/prepare.py 和 run.py 从新目录复跑，[10 条证据](evidence/06-apps.jsonl)去除耗时逐条一致。只读核验发现注入的关联错误，实体核验发现原逻辑遗漏的别名重复 |
| 故障与性能 | python deploy/benchmark.py 与 python deploy/queue_smoke.py --interrupt-broker --crash 通过。主项目 736 个最终结果，0 缺失。固定模拟延迟下 1/2/4 实例三轮吞吐中位数 8.19/15.39/26.27 项每秒。Redis 限流后 429 从 25/32 降至 0/32。python deploy/verify_06.py 归档复核通过 |
| Linux CI | 三端构建测试、归档复算、Compose 启动、HTTP、浏览器演示、队列故障与清理通过。实际应用和扩容实验在 Windows 本机执行，CI 只核对其归档 |

无已确认模型预算，未调用真实模型。未验证生产部署、真实费用、Java 自动门禁或线上实际缺陷。07 待在新对话开始。

## 07｜已完成

2026-12-27 · main · 基线 [7abdaf9](https://github.com/I-Eleanor/EvalGate/commit/7abdaf940f83684da5b4ac7d4303eb6d3c56980a) · [逐项验收](ACCEPTANCE.md) · [演示、个人贡献、简历与模拟追问](learning/07-interview.md)。仅更新文档与脱敏证据。

| 验收范围 | 本机实际执行及结果 |
|---|---|
| Java | server 下 `.\mvnw.cmd -B -ntp clean verify`，Testcontainers MySQL，12 通过、0 跳过，JAR 构建成功 |
| Python | engine 下 `uv lock --check`、`uv sync --locked`、`uv run --frozen pytest -q`，50 通过 |
| Web | web 下 `npm.cmd ci --prefix ../contracts --no-audit`、`npm.cmd ci --no-audit`、`npm.cmd run generate`、`git diff --exit-code -- src/api.gen.ts`、`npm.cmd test`、`npm.cmd run build`，类型一致、11 通过、构建成功 |
| 双应用 | 根目录 `python deploy/verify_06.py` 复算通过。`engine\.venv\Scripts\python.exe deploy/targets/run.py $lab` 复用已有隔离依赖，10 条与原记录只差耗时。压测与故障数据沿用 06 |
| 工作台 | `docker version` 可见 Linux Server。新建独立项目后 `docker compose -f deploy/compose.yaml config -q`、`docker compose -f deploy/compose.yaml up -d --build`、`python deploy/smoke.py`、`npm.cmd --prefix web run demo` 通过。另用 API 登记非关键组，Chrome 验证两行差异。4 批共 10 个执行、11 次尝试。对照项目名后 `docker compose -f deploy/compose.yaml down -v --rmi local`，该项目无残留容器或卷，后台引擎保留 |
| 交付 | 按 PRD 列证据、截图与复现方法。贡献依历史分工，附简历文字与四轮模拟问答。未记录本人独立复验或面试表现 |

07 交付完成。PRD 部分满足，未实现自动发布建议。真实模型、成本与上线效果未验证。本轮开发结束。

## 2026-12-28｜第二轮规划已提交，08 待开始

以 5f6c952 为首轮基线，用户授权更新目标与分会话协作约定。[v0.2 清单](ROUND2.md)与[08–14 路线](ROADMAP.md)已编排。07 的验收结论不变。本次仅核对接入边界、更新规划文档与链接，未启动技术审计或第二轮代码开发。

## 08｜全面技术审计与验收基线已完成

2026-12-28 · main · 输入 8fe50a4，对照 5f6c952 仅文档有差异。[审计报告](AUDIT-08.md)第 3 节记录命令、环境与实测，第 4 节冻结后续样本及验收范围。[学习档案](learning/08-audit.md) · [交接](HANDOFF.md)。

- Java clean verify 12 通过，Python pytest 50 通过，Web test 11 通过、build 成功。独立 Compose 启动和 HTTP 检查通过。API 四批验证同指纹不同结果、超时重试、非 fixture 目标和改名场景。Chrome 三批固定样本通过，清理后无该项目容器或卷。
- verify_06.py 复算通过。另用 deploy/targets/run.py 在固定提交临时副本复跑 10 条，忽略 durationMs 后与归档逐行相同。未重跑压测和原应用完整测试，未调用模型。无业务变更。09 待新对话开始。

## 09｜通用 HTTP 目标与工作台接入已完成

2026-12-28 · main · 输入 1715a26。[接入与证据](HTTP-09.md) · [学习档案](learning/09-http.md) · [交接](HANDOFF.md)。

- Java clean verify 13 通过，Python pytest 67 通过，Web generate、11 项测试、构建通过。verify_06.py 仅复算归档。
- 独立 Compose 启动，Chrome 工作台登记版本、创建用例并跑通 8 批。16 条 RabbitMQ 副本、16 条 HTTP 收件与 MySQL 最终结果匹配。回调重传均 200，无额外收件。双通过、受控错误、超时、同契约换服务、重定向、超限、漂移、断连符合预期。
- Chrome 固定样本三批通过，队列停启、崩溃、死信与恢复通过。清理后本次项目无容器或卷。没有接入两应用、调用模型、实现门禁或重跑压测。10 待新对话开始。

## 10｜两个首批应用的工作台集成已完成

2026-12-28 · main · 输入 e01c987。[应用验收](APPS-10.md) · [验证](VALIDATION.md) · [学习档案](learning/10-apps.md) · [交接](HANDOFF.md)。

Chrome 13 批 26 执行，12 通过、3 业务失败、11 执行异常、0 缺失，覆盖十条历史条件、无读端和字段映射对照。确认注入断链与最终别名冲突，原字段组存在缺证漏检。独立 HTTP、固定样本、队列故障通过，两栈已清理。11 待新对话开始，未调用真实模型。

## 11｜真实模型效果对照已完成

2026-12-29 · main · a0866a9 → 8cda1c4 封存 → 本次交付。[真实配对](MODEL-11.md) · [脱敏明细](evidence/11-model.jsonl) · [验证](VALIDATION.md) · [学习](learning/11-model.md)。同一 Flash 两提示配置，24 次真实请求，12 对不变，两侧各 12/12。实际扣款未知。双应用、HTTP、Chrome、固定样本、队列故障复验通过。12 已接手。

## 12｜自动质量门禁与报告已完成

2026-12-29 · main · 输入 3203a77，远端与本机一致，CI 52428613646 成功。[交付矩阵](GATE-12.md) · [验证](VALIDATION.md) · [学习](learning/12-gate.md) · [交接](HANDOFF.md)。

Java 按最终断言配对，终态与 gate-v2 门禁同事务保存。V2 → V3 旧报告不补判。两轮各 10 批，重启前后 API、MySQL、Chrome 核对通过。Java 17、引擎 71、部署测试 20、Web 12 项通过。双应用、独立 HTTP、队列故障、固定样本与 11 离线复算通过。未新增模型调用、生产部署或正式压测。13 已接手。

## 13｜可观测性、故障与性能复验已完成

输入 3b9fac8，远程 main 一致，CI 52452758908 成功。

2026-12-29 · [诊断与复验](OBSERVE-13.md) · [验证](VALIDATION.md) · [练习](learning/13-observe.md) · [交接](HANDOFF.md)。七批 HTTP 故障，14 个执行均有目标账本依据，重复生效、未解释丢失均为 0，2 项明确缺失仍复核。1/2/4 Worker 各三轮，吞吐中位 12.02/21.50/22.54 项每秒。四实例受共享预算影响，关闭限流后半数被拒。三端、双应用、HTTP、门禁、升级重启和队列通过。模型只离线复算。14 已接手。

## 14｜端到端产品验收与交付已完成

输入 4801487，已核对远程 main 与 Actions 52481726247。

2026-12-29 · [逐项报告](DELIVERY-14.md) · [复现](REPRODUCE-14.md) · [证据](evidence/14) · [贡献](learning/14-delivery.md)。干净检出从空库复跑，Java 17、引擎 75、部署 29 加交付反例 4、Web 12 项通过。默认栈、队列故障、独立 HTTP 8 批、120 对分页、双应用 13 批、门禁 10 批通过。旧报告升级、重启及另库还原通过。六套环境已清理。会话 11 和 13 的历史模型、故障与扩容记录仅复算。未调用模型，未发布。第二轮到此结束。

## 15｜第三轮产品与源码审计

2026-12-29，main 基线 c903d5f。用户授权第三轮，一对话一项交付，失败修复并重跑。已完成[源码审计与本地验收](AUDIT-15.md)、[标准](ROUND3.md)和阶段拆分。Java 17、引擎 75、部署 33、Web 12 项通过，两端构建通过，四组归档复算通过。未新增模型调用，未实现 16。推送及 CI 以 git log -1 -- docs/AUDIT-15.md 对应的 Actions 为准，若失败则留在 15。

## 16｜数据集导入与版本管理

2026-12-29 · 输入 bf16249，已核对远程 main 与 15 CI。[逐项验收](DATASETS-16.md) · [学习档案](learning/16-datasets.md) · [交接](HANDOFF.md)。

本机 Java 22、引擎 75、部署 33、Web 15 项通过，构建与契约检查通过。JSONL 工作台从空项目导入 100 条，支持版本比较和重传，含 500/501、体积边界、坏行、并发冲突及中途回滚。任务 7/8/9 共 602 项与独立收件匹配，重启后报告一致。固定样本、单条 HTTP、质量门禁、队列故障复验通过，两套临时环境已清理。双应用、历史模型和性能仅离线复算，未执行下一阶段。

[实现提交 81505e5](https://github.com/I-Eleanor/EvalGate/commit/81505e5e7ce0bcd72df28c8cacda606aa99c673b) 与远程 main 核对一致，[Actions 52537947140](https://github.com/I-Eleanor/EvalGate/actions/runs/52537947140) 完整通过，含新增数据集工作台和 602 条收件验证。16 实现已验收。仅交接文档另提交，确认对应 CI 后停在 16，17 待新对话。

交接提交 654c9b8 的 [CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52539528578) 在 409 后提交新修订时超时。修正按钮的可用状态与验收脚本同步检查。另起独立栈，Web 15 项、构建、两轮各 602 条和 20 次连续冲突后发布均通过，已清理。[复验](evidence/16/recheck.txt)。以最新修复提交的完整 push 工作流为最终交接条件。

## 17｜通用评测器和指标契约

基线 71060a5，[16 最终 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52541465590) 成功。新增 metrics-v2 和三种受信规则，套件版本冻结，签名观测和 Java 重算贯通工作台。Java 24、Python 107+33、Web 16 通过。新协议 BLOCK 与缺证 REVIEW、旧套件复跑、重启摘要、602 条收件、队列中断和门禁矩阵通过。[逐项验收](METRICS-17.md)。本地验收完成，交接以该提交的完整 push 工作流成功为准。

## 18｜Agent 轨迹评测

从 4a6828a 接手，[17 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52660358958) 已通过。完成 trajectory-v1、独立工具与预约账本、签名重算、工作台逐步证据和六项分母。任务 33 核验 114/120，另 6 项缺证，符合预设。Java 26、Python 125+33、Web 17、602 条收件、历史摘要、门禁、队列与签名指标回归通过。[验收记录](TRAJECTORY-18.md)。最终交接以本提交 push CI 全部成功并核对 SHA 为准，19 待新对话。

## 19｜RAG 与语义评分

从 135f09c 接手，18 CI 52664544886 通过。[19 验收](RAG-19.md)完成版本化排名导入、双端核验、统计与模拟裁判。旧排名 28 对复算，手算 9 对，用户提供 4 条人工判断。Java 28、Python 145+35、Web 18，跨端、重启、队列与旧协议回归通过。最终交接以本提交 push CI 成功且远程一致为准。20 待新对话，尚无新模型授权。

## 20｜封存的真实多模型实验 · 人工盲核部分完成

从 fe5ebb0 接手，19 CI 52777092602 成功。封存 48b2ea7 与另行获批的格式复测 8307feb。真实 338 次，含 Pro 140 次。100 个独立题目，140 对主实验，Flash 改提示 10 次，Flash 裁判两批各 24 次。首轮格式失败全部保留，复测输出 48/48 合规，用户按简化分组判断 4/24，20 条人工缺失，AI 对照单列。[逐项依据](STUDY-20.md)。Java 29、Python 145+61、Web 19 通过，真实存档 280 个执行逐项对账，门禁 BLOCK。只有工程及实测结果完成，保留 20，不复用授权。
