# 架构与技术基线

配合[总览](01-SUMMARY.md)阅读。下文保留首版架构目标和各阶段实现记录。首轮见[07 验收](ACCEPTANCE.md)，第二轮见[14 交付](DELIVERY-14.md)。

## 仓库与进程

```text
server/       Maven 单模块，按业务包划分，含迁移与测试
engine/       Python 单包，api、worker 两个入口，adapters、checks、contracts 共享
web/          React 单页应用，按 projects、suites、tasks、reports 组织
contracts/    HTTP OpenAPI、消息 JSON Schema、跨语言正反例
deploy/       Compose 与示例环境变量，密钥不入库
docs/         设计、决策、验收、交接与学习档案
.github/workflows/   CI
```

| 组件 | 职责与权限 |
|---|---|
| Web | 项目/版本、用例集、任务、对比报告四个区域。只访问 Java 的公开 API。不接触数据库、MQ、模型密钥或 Worker 凭证。 |
| Java catalog | 管项目、不可变应用版本和用例集版本。通过模块接口提供快照。 |
| Java evaluation | 拆分执行单元、认领租约、管理尝试和结果。持有任务状态更新权。 |
| Java dispatch | 同事务登记待投递事件，后台发布与核对超时。调用 evaluation 的状态转移接口，不跨包直接改表。 |
| Java reporting | 在终态事务按冻结策略保存配对、原因与建议。浏览器展示差异和证据。Java 是平台 MySQL 唯一读写服务。 |
| FastAPI | 单独进程，提供 Python 运行健康检查及必要内部诊断。无前端业务入口，不消费队列，不代表 Worker 健康。 |
| Worker | 消费 RabbitMQ，向 Java 认领并续租，在隔离应用上执行场景，产生脱敏证据并回调。每实例独享一个 SQLite 持久卷，只存待回传结果。稳定实例名绑定卷，缩容前排空。 |
| Python 评测库 | 受控适配器调用测试应用 API，必要时用只读账号核对隔离测试库。断言是可复用函数，pytest 运行固定样本与回归测试，Worker 直接调用函数，不并发启动 pytest.main。 |

Java 各包按需要设 HTTP 入口、应用服务、领域规则、持久化适配器。事务边界放在应用服务。跨包只调用公开接口，避免为每个模块建立独立服务或复制模型。

## 通用性边界

- 平台核心只识别适配器标识、版本快照、场景输入、规则、结果、证据与用量。工单字段、景点 ID、第三方认证和调用顺序留在对应适配器和场景夹具内。核心表、队列协议、UI 和门禁不得按项目名称分支。
- 接入第三个应用只需登记受控适配器、目标引用、场景与规则。适配器负责能力声明、夹具隔离、调用、观察、断言及清理，输出统一证据。缺少核验能力时明确标为证据不足。禁止加载任意用户代码。
- 被测应用独立部署。EvalGate 不导入其业务包、不共享生产数据库、不复制原 RAG、Agent 或评测脚本。已有结果按版本化数据导入或通过受控接口读取。可比性由样本和指标口径决定。
- 09 与 14 已在独立单位换算服务上验证 http-v1。换同契约服务只需修改部署和清单。

## 03 已落地的执行边界

[core.py](../engine/evalgate/core.py) 接收单场景、执行与隔离标识以及受控注册表。Adapter 声明能力、夹具、场景匹配与异步执行函数。只有注册入口 [samples.py](../engine/evalgate/samples.py) 组合具体应用。适配器将观察结果转换为安全事实和断言，核心统一计时和归类。独立的 counter 测试验证扩展路径。04 由独立 Worker 调用同一评测函数，FastAPI 仍只做健康检查。

## 版本基线

01 依赖按构建文件与锁文件管理。后续依赖仅为选型，尚未完成整套联调。工具链补丁、传递依赖与镜像摘要在对应阶段实测后锁定。Java 用 Maven Wrapper 和 Boot BOM，Python 用 pyproject.toml 与 uv.lock，Web 用 npm 和 package-lock.json。只引入当前阶段用得到的依赖。

| 层 | 选型 | 引入时机 |
|---|---|---|
| Java | JDK 21、Maven Wrapper 3.9.16、Spring Boot 4.2.0、Spring MVC、Actuator、JUnit | 01 仅 Web 与健康检查、测试 |
| 数据 | MySQL 8.4 LTS、MyBatis-Plus 3.5.19 对应的 boot4 starter、Flyway MySQL、Testcontainers | 02，显式 SQL 处理认领和并发更新，真实 MySQL 验证事务 |
| Python | Python 3.12、FastAPI 0.168.5、Uvicorn 0.58.0、Pydantic 2.14.4、HTTPX 0.29.0、pytest 9.2.0 | 01 健康检查，03 适配器、异步测试 |
| 异步 | RabbitMQ 4.x、Spring AMQP、aio-pika 10.2.7、aiosqlite 0.22.1、Redis 8.x、redis-py 8.2.1 | 04。无共享配额时不依赖 Redis |
| Web | Node 24、npm 11、React/React DOM 19.3.1、TypeScript 7.1.2、Vite 8.4.6、Vitest 5.1.2 | 01 空页面与类型检查 |
| Web 业务 | React Router 7、Ant Design 6、TanStack Query 5、原生 fetch | 05。服务端状态交给 Query，筛选条件放 URL，不另引全局状态库 |

选型依据见 [Spring Boot 系统要求](https://docs.spring.io/spring-boot/system-requirements.html)、[MyBatis-Plus 安装说明](https://baomidou.com/en/getting-started/install/) 和 [Vite 开发指南](https://vite.dev/guide/)。兼容性结论以锁文件和三端测试为准。

## 启动、交付与访问边界

- 01 各端独立启动。Java 8080 暴露 `GET /actuator/health`，Python 8000 暴露 `GET /health`，Vite 5173 提供空页面。健康检查只判断本进程，无 MySQL、队列或模型要求。Compose 先校验基础服务定义，业务依赖按阶段加入。
- 完整联调先启动 MySQL、RabbitMQ 和按需 Redis，等待就绪，Java 执行 Flyway 并启动调度，再启动 Python API、Worker 和前端。Worker 以独立心跳、消费者数和积压监控。命名实例 worker-1、worker-2 等使用不同卷，不共享 SQLite 文件。
- 05 已配置本地 Vite 和 Compose nginx 同源代理，只有 /api/v1/ 转至 Java，禁止代理 /internal。首版只供本机或隔离测试网使用，默认绑定回环地址，禁止公网开放。内部回调需服务凭证，跨主机使用 TLS。适配器目标从受控配置按引用解析，禁止提交任意 URL、脚本、仓库或明文凭证。
- CI 按三端分开执行。Java 验证 Wrapper 构建和健康测试；Python 冻结安装后跑 pytest；前端 npm ci、类型检查、测试与构建。另跑 Compose 配置校验。02 已加入 Testcontainers MySQL 集成测试、Compose 数据库就绪检查与 Flyway。04 已加入消息样本校验、RabbitMQ 停启和进程故障实验。默认使用固定样本，不访问付费模型。
- 只在有共享配额时启用 Redis。延后 Spring Cloud、Kubernetes、独立指标服务、语义裁判与实时推送，分别由独立部署需求、运维压力、标注和实时性要求驱动。

## 05 浏览器读写边界

- [工作台](../web/src/App.tsx) 负责项目选择、版本选择、用例集、计划数和历史。[样本入口](../web/src/sample.ts) 独立登记受控目录，任务和报告不按项目或规则名分支。当前仅列出 fixture 版本供选择。
- [API 客户端](../web/src/api.ts) 使用同源 fetch。React Router 将项目、任务、差异筛选和证据配对放在散列路由，刷新直达详情无需服务器回退。TanStack Query 管理请求与缓存。Ant Design 表格和详情按需加载。
- [任务页](../web/src/Detail.tsx) 仅在 Java 返回终态后获取报告，按服务器给出的配对比较。展开证据后才取该场景的执行记录和两侧尝试，用 finalAttemptId 标识最终结果。页面不推导门禁，不保存回调令牌。
- 协议工具独立锁定在 contracts 中。openapi-typescript 7 使用 TypeScript 5 生成类型，web 继续用 TypeScript 7 检查与构建。CI 重生成后比对 Git 差异。

## 06 实验边界

[双应用测试运行器](../deploy/targets/run.py)调用同一个 evaluate 和两套独立断言，通过私有管道与单次执行专属的测试端通信。仅应用侧测试驱动导入各自固定提交中的代码。智扫通用只读连接独立核验临时工单库，旅游助手同时观察原始和结构解析后的草案。应用代码及虚拟环境不进入引擎镜像。没有新增平台数据库表、公开 API 或任意地址解析。

[实验 Compose](../deploy/bench.yaml)复用构建好的 Worker 镜像，测试进程各自挂载只读入口与专属 journal 卷。替换默认消费者期间只提交固定探针。模拟上游和 Redis 仅容器网络可达。恢复默认消费者后才做单实例崩溃测试。见[运行记录与局限](SYSTEM_TESTS.md)。

## 09｜受控 HTTP

[目标清单](../deploy/http-targets.json)以只读挂载供 Java 与 Worker 独立读取。Java 只发布公开配置，Worker 从专用环境变量解析凭证。HTTP 适配器注入 evaluate，复用任务、消息、认领、暂存和报告。目标不访问 Java、MySQL 或原应用仓库。示例服务独立于平台镜像。固定样本的专用规则清单移入[资源](../server/src/main/resources/fixtures.json)，与 Python 离线适配器交叉测试。详见[信任边界](HTTP-09.md)。

## 10｜私有实验服务

[独立覆盖文件](../deploy/apps.yaml)为 Java 和 Worker 只读挂载同一映射。Worker 在容器网向 eg-apps 发送受控请求。接收端用 docker compose exec -T 的双向管道接通宿主实验进程。宿主只为当前配对准备两个独立归档和虚拟环境入口，按 deployment 选择已准备进程。只在收到请求后执行场景。工单用另一个 SQLite 只读连接取证，行程从图的最终对象提取地点，再由进程外规则映射。Worker 和 Java 仅处理声明的标量，外部细节按操作键联查[记录](APPS-10.md)。默认栈、单位换算演示与 CI 不需要原应用。

## 11｜模型实验边界

[实验驱动](../deploy/run_model.py)通过项目 API 注册两个受控部署。独占队列和单 Worker（EG_SERIAL=1，预取一条）逐批下发，接收进程只经私有管道交给宿主驱动。驱动验证封存配置及预期收件，再通过 HTTPS 请求供应商，凭证仅读取到该进程内。Worker、Java、前端均不接触模型凭证。只传编号，模型输入从合成数据构造。默认 Compose 沿用预取两条，不加载实验或应用。详见[对照与限制](MODEL-11.md)。

## 12｜Java 决策与工作台

[Catalog](../server/src/main/java/io/evalgate/catalog/Catalog.java) 在计划阶段复核两侧指纹与受控映射，固化变更范围。[Evidence](../server/src/main/java/io/evalgate/evaluation/Evidence.java) 复算回调并生成已核验规则集合。[QualityGate](../server/src/main/java/io/evalgate/evaluation/QualityGate.java) 在原收尾扫描内读取最终结果，在同一事务写入[终态和报告](DATABASE.md)。没有新的服务、部署动作或跨任务聚合。

工作台按[API](API.md)读取已保存的结论，展示规则变动、错误码和非关键分组。旧任务仅展示原状态对比。门禁面向同批提交的角色。跨批实验按 [11 的 side](MODEL-11.md) 离线归组。平台核心不读取两个原应用、实验清单或模型凭证。

## 13｜从任务到收件

[只读诊断](../deploy/observe.py)从 Compose 本机查 RabbitMQ、MySQL 和 Worker 独占的 SQLite。Java 在发送确认、结果事务返回、终态事务返回时写关联日志。Worker 在认领、取令牌、落盘、重传和隔离时记录状态。用 traceId 选任务，按 executionId 与 generation 联查发件箱及尝试，按 attemptId 和 isolationId 查目标收件。日志不参与业务决策。详见[复验](OBSERVE-13.md)。

[实验覆盖](../deploy/observe.yaml)保留 09 的版本登记、消息、正式消费者、单次 HTTP POST 和回调。eg-primary 使用[单位换算服务的子类](../deploy/observed_target.py)，在响应前写入实验账本，施加固定时延和上游配额。w1–w4 复用同一引擎镜像，每个实例两个槽位和一份独立卷。普通 Worker 与扩容组不同时消费。没有增加常驻服务、公开端点或应用仓库挂载。

工单、行程和模型实验仍使用原配置。可选 Redis 令牌桶仅在显式配置的 Worker 内运行，在适配器校验通过后、HTTP 请求前取令牌。等待在执行总预算内，连接故障时关闭出站。Java 和 Worker 继续禁止 HTTP 场景重试。

## 16｜导入和版本比较

[工作台](../web/src/Datasets.tsx)仅在 HTTP 项目显示数据集面板。预览和发布发送原文件字节，避免浏览器解码替换坏字符或 JSON.parse 丢失重复字段。[Java 逐行读取](../server/src/main/java/io/evalgate/catalog/JsonLines.java)在事务外检查整批，发布再校验并绑定预览摘要。沿用 [Catalog](../server/src/main/java/io/evalgate/catalog/Catalog.java) 的单事务和只读分页。预览不持久化，浏览器不向本地存储写入文件。比较时检查页总数与版本用例数相等。调度、Worker 和报告继续使用原冻结版本。

## 17｜通用评测器与指标契约

浏览器选择套件协议，Java 预览与发布共用 Metrics 校验。Worker 只向清单内服务传输入与部署，观测端持有独立签名密钥。Java 按本次尝试和目标校验观测、按快照重新计算，QualityGate 继续读取最终尝试的 verified_rules。[协议](../contracts/metrics-v2.md)。

## 18｜Agent 轨迹评测

trajectory-v1 把工具名映射到业务目标，按前置依赖检查调用。外部观测器从独立工具服务的只读账本取得步骤和提交行。模拟决策服务无法挂载账本或读取签名密钥。Worker 生成断言，Java 验签后独立重算，QualityGate 仍只读取最终尝试。见[数据流和工作台](TRAJECTORY-18.md)。

## 19｜RAG 与语义评分

受信观测器按 deployment 选择存档列并运行固定模拟器。Worker 计算命中证据，Java 验签后从冻结输入独立重算。浏览器加载全部配对后按 K 计算宏平均。历史数据不进入在线应用或模型。 [协议](../contracts/rag-v1.md) · [操作与验收](RAG-19.md)

## 20｜模型实验准备

将推理和工作台回放分离。操作者进程保管授权与原始响应。按封存顺序串行访问指定接口，先将待发记录刷盘，后追加响应记录。推理网络异常时不自动重发。独立观测器只读挂载脱敏文件，按输入摘要签名。复用 metrics-v2 的 Worker 校验和 Java 重算。回看、重播和浏览器请求不会触发推理。 [协议](../contracts/study-v1.md) · [实测与未验证项](STUDY-20.md)
