# 会话 20｜封存的真实多模型实验 · 人工盲核部分完成

只接续 20。输入 fe5ebb0，初始本地、远程 main 一致，[19 CI](https://github.com/I-Eleanor/EvalGate/actions/runs/52777092602) 通过。当前提交用 git log -1 与 git ls-remote origin refs/heads/main 核对，并查同 SHA 的 [Actions](https://github.com/I-Eleanor/EvalGate/actions/workflows/ci.yml)。

[实验报告与恢复步骤](STUDY-20.md) · [清单](evidence/20/manifest.json) · [复测](evidence/20/judge-plan.json) · [汇总](evidence/20/summary.json) · [协议](../contracts/study-v1.md) · [学习记录](learning/20-study.md)

- 封存 48b2ea7，复测 8307feb。授权 314 + 24 次均已用完。Pro 仅 140，Flash 198。累计上限 2.40 元，时段估算 0.156408 元，未核对账单。禁止重发。100 题首对 Flash 63、Pro 60，改善 9、退化 12，区间跨零。任务 3 的独立回放有关键退化，门禁 BLOCK。
- 首轮裁判 48/48 格式无效。保留原分母，单独获批的复测 48/48 格式有效。用户不知两侧身份和裁判输出，按分组说明判断 4 条，另有 20 条没有人工判断，用户委托 AI 处理。AI 已另做全表对照，不得冒充人工。按封存的全量人工盲核目标，缺项仍受阻。不能把工程回归通过解释成全量人工校准完成。
- 若补人工证据，只使用原有盲表与原编号，需由未见结果的标注者给出缺失判断，保留本轮原始记录，另列新版本。不要改动原实验清单、删样本、覆盖首轮失败或使用额外预算。私有文件、原始回答及密钥只在仓库外，禁止提交。用引擎虚拟环境执行 python deploy/check_study.py 离线复核。

## 同编号恢复指令

继续 EvalGate 第三轮会话 20「封存的真实多模型实验」。只做本阶段，验收后停下并提醒换对话。核对 I-Eleanor/EvalGate 本地、远程 main、工作区和 CI。阅读 README、AGENTS、HANDOFF、PROGRESS、ROADMAP、ROUND3、AUDIT-15、PRD、KNOWN_ISSUES、16–20 专项文档、MODEL-11、ARCHITECTURE、DATABASE、API、DECISIONS、VALIDATION，相关契约、应用接入代码、模型与检索证据、源码和测试。上级本地交接只在本机读取。

对照 ROUND3 共同和 20 专项标准。原始实测与单独复测均结束，不得再用旧授权。核对已完成的 4 条用户判断和另列 AI 对照，保持 24 条盲核分母，处理人工缺失并复验。禁止修改被测应用、运行上传脚本、破坏历史、提交私有数据或提前进入下一编号。完整验收后更新交接、提交同步、等待 Actions、核对 SHA，全部通过才给下一编号开场白。
