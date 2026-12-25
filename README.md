# EvalGate｜AI 应用自动化评测与质量保障平台

**新会话先读 [AGENTS.md](AGENTS.md) 和 [交接单](docs/HANDOFF.md)。每个对话只做一个阶段。**

目标是让开发者在更换模型、提示词、知识库或代码后，判断业务结果是否退化。首批计划接入智扫通与旅游规划助手。

## 从这里接手

1. 收到 ZIP 时先解压，在 EvalGate 目录中工作。已有同名工作目录时先比较修改，勿覆盖未提交工作。
2. 查看 [交接单](docs/HANDOFF.md)、[进度](docs/PROGRESS.md) 和 [阶段表](docs/ROADMAP.md)。Git 可用时用 git status 和 git log -1 核对版本。
3. 原始包内的 history.bundle 保存打包前的 Git 历史。需要恢复历史时，从解压目录的上一级执行 git clone EvalGate/history.bundle EvalGate-work，在新目录工作。不要克隆到已有项目上。若已有更新仓库，优先使用最新确认版本。
4. 没有远程仓库时，每次结束都要交付最新版完整包，下一次只上传最新包。以后打包应重新生成 bundle，不要提交 bundle 本身。

## 文档入口

- [产品需求和业务验收](docs/PRD.md)
- [架构边界](docs/ARCHITECTURE.md) · [数据约束](docs/DATABASE.md) · [接口约束](docs/API.md)
- [决策记录](docs/DECISIONS.md) · [风险与待办](docs/KNOWN_ISSUES.md)
- [学习档案与面试](docs/INTERVIEW.md)

当前交付仅包含立项文档。运行、构建和测试命令在会话 01 实测后加入。
