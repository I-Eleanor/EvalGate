# 会话 06 已完成｜请新开对话进入会话 07

2026-12-27 · [I-Eleanor/EvalGate](https://github.com/I-Eleanor/EvalGate) · main · 基线 89e6814 · [实验与数据 f0bd7e9](https://github.com/I-Eleanor/EvalGate/commit/f0bd7e9e312c602695164d1306f00aaf067e72e6)。归档提交紧随其后，执行 git status -sb、git log -1 与 git ls-remote origin refs/heads/main 核对。07 待开始，原对话不得进入。

## 已交付与可复现范围

- [系统实验](SYSTEM_TESTS.md) · [阶段记录](PROGRESS.md) · [学习档案](learning/06-system.md) · [Actions 52102705248](https://github.com/I-Eleanor/EvalGate/actions/runs/52102705248)。根目录 `python deploy/verify_06.py` 可复核归档，实际重跑依赖见实验页。Java 12、Python 50、Web 11 项通过。Windows 两个新 Compose 项目分别启动验证，完成后各自清理，未重置 Docker。
- [实际应用隔离对照](evidence/06-apps.jsonl)。智扫通 695d69d 工单路由与只读库观察，原重放测试遗漏注入的关联损坏。旅游助手 cdeb266 实际工作流接受模拟别名重复草案，独立判断 poi-1 在第 1、2 天重复。原相关测试分别 10、94 项通过。两套全新实验环境各 10 条，除耗时外一致。同提交下改变受控条件，应用级测试入口与默认队列分离。
- [队列故障](evidence/06-queue.txt) · [性能](evidence/06-bench.jsonl)。首套 23 批共 736 项，各有独立最终尝试。1/2/4 实例固定 200 ms 模拟等待，吞吐中位数 8.19/15.39/26.27 项每秒。模拟共享上游 429 从 25/32 到 0/32，限流需要等待。不能推算真实模型或生产环境容量。
- [风险](KNOWN_ISSUES.md)。本机引擎已恢复，优先用 docker version，勿反复启动 Desktop 打扰用户。Hub 分类接口曾报 502，镜像拉取成功。若引擎离线且界面已退出，原机仓库上一级 Start-EvalGateDocker.ps1 有备份旧套接字后重启的本地处理方法。应用脚本和 Compose 凭证分离。原机上一级 EvalGate-HANDOFF.local.md 仅本地读取，禁止提交、打包或公开。
- 真实模型缺已确认预算，未调用。Java 门禁、费用、生产权限、线上缺陷、真实应用在浏览器中端到端运行均未验证。别把模拟指标、人工研判或 AI 操作说成用户亲自完成。

## 07 待开始，必须换对话

按[路线图](ROADMAP.md)和 [PRD](PRD.md) 逐项出示证据、演示、划清贡献、完成简历描述和模拟追问。缺项如实记录，不自动增加实现范围，不调用无预算模型或处理生产数据。按 AGENTS.md 交付验收证据与遗留问题，完成后项目停止，不扩展阶段。

## 新对话开场白

> 继续 I-Eleanor/EvalGate，会话 07「项目验收与面试」。本地目录 D:\codex\internship\EvalGate-work，main 分支，06 实验提交 f0bd7e9，先用 git status -sb、git log -1 和远程 main 核对其后的 06 归档版本。先读 AGENTS.md、README.md、docs/HANDOFF.md、PROGRESS.md、ROADMAP.md、KNOWN_ISSUES.md、全部设计文档、SYSTEM_TESTS.md、学习档案和上一级 EvalGate-HANDOFF.local.md（仅本地读取）。沿用 D01–D16，由你主导，对照 PRD 逐项出示证据，完成演示、个人贡献说明、简历描述和模拟追问。区分实际应用、受控故障、模拟性能与未验证的真实模型、自动门禁及成本。不要虚构上线或个人贡献。优先复用运行中的 Docker 后台引擎，避免弹窗。更新验收记录和交接，同步 GitHub。只做本阶段，完成后停下并提醒我如需其他工作请更换对话，本轮开发结束，不自动扩展需求。
