# 架构边界｜立项约束

React + TypeScript 展示任务和版本差异。Java Spring Boot 负责业务接口、任务状态和发布建议，MyBatis-Plus 访问 MySQL。Python FastAPI 和 pytest 负责适配应用、运行评测及返回证据。RabbitMQ 传递异步任务，Redis 用于必要的共享限流或缓存。Docker Compose 用于本地联调，GitHub Actions 用于持续集成。
会话 01 需要明确服务边界、依赖版本、进程启动顺序、失败路径及最小接口。这里是选型意向，尚无运行服务。
