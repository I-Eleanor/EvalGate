# 会话 05 已完成｜请新开对话进入会话 06

2026-12-27 · [I-Eleanor/EvalGate](https://github.com/I-Eleanor/EvalGate) · main · 实现 19a07e0 · 验收代码 b416fce · 05 归档提交紧随其后。先核对 git status -sb、git log -1 与远程 main。06 待开始，原对话不得执行。

## 交付与实际结果

- [启动和演示](../README.md#浏览器固定样本演示) · [浏览器接口](API.md) · [学习档案](learning/05-web.md)。React 工作台支持固定样本载入、提交与丢响应后同键确认、任务进度、历史、按场景及重复号配对、失败断言和脱敏证据。浏览器只访问 Java 公开 API。
- [Actions 52046082444](https://github.com/I-Eleanor/EvalGate/actions/runs/52046082444) 通过。[日志摘录](evidence/05.txt)记录 Java 12 项、Python 49 项、Web 11 项、容器健康检查、Chrome 三批任务及队列回归。正常候选两项通过。alias 候选在第 1、2 天重复 poi-1。timeout 候选尝试两次，计一项执行异常。三批均为受控替身。无实际应用缺陷结论。
- [风险与排查](KNOWN_ISSUES.md)。本机 Docker Desktop 初始化套接字失败，未重置，完整容器联调在 Linux CI 运行。本机用临时接口替身验证 Chrome。Java 扫描可能滞后一个周期。门禁未计算，真实费用未知。未验证实际应用、模型、正式部署或性能。
- 本地工程上一级 EvalGate-HANDOFF.local.md 仅供本地读取，禁止提交、打包或公开。后续交接保留此提示。AI 主导，用户参与关键逻辑阅读、故障排查和验收。

## 06 待开始，须新开对话

范围以[路线图](ROADMAP.md)和[验证计划](VALIDATION.md)为准。验证 Compose 可复现启动、两个真实应用隔离接入、版本与样本基线、故障复现及性能数据。真实模型另列实验，先核对访问权限、预算、隔离和日志脱敏。禁止使用生产数据、公开凭证、把固定样本当真实缺陷或把未跑过的实验写成成果。按路线图出示实际记录、同步和交接后停止，禁止进入 07。依赖不足明确记录受阻与恢复条件。

## 新对话开场白

> 继续开发 I-Eleanor/EvalGate，会话 06「系统测试、部署与性能」。本地目录 D:\codex\internship\EvalGate-work。请先读 AGENTS.md、README.md、docs/HANDOFF.md、PROGRESS.md、ROADMAP.md、KNOWN_ISSUES.md、全部架构设计文档和上一级 EvalGate-HANDOFF.local.md（仅本地读取），核对 main 的 05 归档提交。沿用 D01–D16，由你主导，简述重要取舍。按路线图验证 Compose 可复现启动、两个实际应用的隔离接入、基线对照、故障复现与性能数据。先核对凭证、预算和隔离条件，真实模型与模拟结果分开记录，未验证项如实标明。实际运行测试，同步 GitHub，更新交接文档、学习档案和项目进度。只做本阶段，完成后停下并提醒我更换对话，禁止自动进入会话 07。
