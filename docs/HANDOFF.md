# 08 已完成｜09 待开始

2026-12-28 · I-Eleanor/EvalGate · main · 首轮 5f6c952 · 规划 8fe50a4。当前交付版本用 `git log -1 -- docs/AUDIT-08.md` 定位。核对 `git status -sb`、`git ls-remote origin refs/heads/main` 和 `gh run list --limit 3`。07 归档见[首轮验收](ACCEPTANCE.md)。

## 08 交付

[审计与复现命令](AUDIT-08.md) · [学习档案](learning/08-audit.md) · [进度](PROGRESS.md)。本机 Java 12、Python 50、Web 11 项通过。独立 Compose 四批 API 和三批 Chrome 完成，清理后无本项目容器或卷。双应用从固定提交临时副本复跑 10 条，仅忽略耗时后与归档一致。没有新业务代码或模型调用。固定样本同指纹可产生三种结果，Java 可接受不完整断言，双应用仅经独立驱动。自动门禁、模型效果与实际成本仍无验收。

## 09 的入口和停止条件

按 [README](../README.md) 准备 JDK 21、Python 3.12、uv、Node 24、Docker。先核对 Server，使用新项目名、空闲回环端口、临时凭证。复现审计探针时只在独立环境执行。08 命令针对历史版本，09 要更新预期并保留原可解释结果。以 [ROUND2](ROUND2.md)、[路线图](ROADMAP.md) 和审计 A1–A5 为准。第三服务全链路、负例、同契约换目标和原回归均通过才可交接。复用 D01–D16，原仓库只读，禁止提前执行 10。

## 会话 09 完整开场白

> 继续 I-Eleanor/EvalGate 第二轮开发。本对话只做会话 09「通用 HTTP 目标与工作台接入」。本机工作目录 EvalGate-work，分支 main。首轮基线 5f6c952，规划 8fe50a4，以 main 上会话 08 审计提交为开发基线，用 git status -sb、git log -1、git log -1 -- docs/AUDIT-08.md 和 git ls-remote origin refs/heads/main 核对版本、工作区与 CI。先读 AGENTS.md、README.md、docs 下的 HANDOFF、PROGRESS、ROADMAP、KNOWN_ISSUES、PRD、ROUND2、ACCEPTANCE、AUDIT-08、ARCHITECTURE、DECISIONS、DATABASE、API、VALIDATION 及上一级 EvalGate-HANDOFF.local.md（仅本地，禁止公开），再查对应源码、测试和契约。
>
> 只实现 09。保持平台独立，保留固定样本回归。用与工单和行程无关的独立受控 HTTP 服务，通过配置登记允许的目标和凭证引用，工作台登记并选择两个版本、创建或导入用例、触发任务，跑通 Java → RabbitMQ → Python Worker → HTTP → 幂等回调 → 报告。用目标实际收件记录、版本和脱敏证据验证双通过、候选业务失败、上游异常。再换同契约目标证明无需改平台源码。核对审计 A1–A5，验证拒绝越界、重定向、超限、密钥暴露和证据缺项，限制超时，未知或不安全操作不得盲目重放。不得按项目名分支、接受任意地址或脚本，不接入或修改两个旧应用，不调用真实模型，不做自动门禁、压测或会话 10。
>
> 由你主导实现与测试，重点汇报取舍、实测和未验证项。按 ROUND2 与 ROADMAP 验收，更新契约、风险、进度、学习档案和交接，提交同步 GitHub，核对远端与 CI。未通过留在 09，通过后提供会话 10 完整开场白。只做本阶段，完成后停下并明确提醒我换对话，禁止自动进入会话 10。
