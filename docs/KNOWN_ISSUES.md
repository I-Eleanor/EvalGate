# 已知风险与接手提示

- Windows 本机 PATH 只有 Java 运行时，已通过指定完整 JDK 21 的 JAVA_HOME 和 Maven Wrapper 验证。uv 0.14.0 在临时工具目录运行，后续终端若找不到 uv，按 README 安装。npm 11.6.2 提示用户级 store 配置未知，未修改系统配置。
- 本机 Docker Desktop Linux 引擎管道未连接。此机只验证了 Compose 配置和本地进程，[CI 容器启动与检查通过](https://github.com/I-Eleanor/EvalGate/actions/runs/51943540452)。会话 02 使用 Testcontainers 前先确认 docker version 能显示 Server。5173 已占用时用 5174，勿关闭其他项目进程。
- 01 未安装业务持久化、中间件或模型相关依赖。MySQL、Flyway、MyBatis-Plus、RabbitMQ、Redis 与 Worker 仍是设计选型，需在对应会话验证。JRE 与 nginx 镜像标签会更新，交付部署时应锁定验证过的镜像摘要。
- 智扫通与旅游规划助手只读过部分源码，未运行。真实模型实验留至会话 06，先核对预算、凭证注入、测试隔离、访问日志脱敏和原有评测覆盖。不得把模拟结果或拟定实验写成真实业务结论。
- 仓库公开，不提交个人交接补充、密钥、私有数据、模型输出、依赖缓存或旧归档。
