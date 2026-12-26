# 03｜回复成功后，怎样知道业务真的完成了？

## 跟一次丢包走完整条路径

在仓库根目录按 [README](../../README.md) 运行离线评测。先读[记录](../evidence/03.jsonl)第 7 行，再与第 8 行比较。

1. [入口](../../engine/evalgate/samples.py) 为每个样本生成独立隔离标识。[核心](../../engine/evalgate/core.py) 查注册表，校验固定场景，计算摘要并限时等待适配器。asyncio.timeout 需要协程让出执行权，不能强行抢占阻塞代码。外部取消继续向上传播。
2. [工单替身](../../engine/evalgate/adapters/handoff_fixture.py) 起初已有一张旧单。多轮诊断后提交，先写入再抛 ResponseLost。客户端没有拿到凭证。[核验器](../../engine/evalgate/adapters/zhisaotong.py) 从只读快照排除旧 ID，确认新增一单，复用原用户、会话和消息 ID 重放。预期 HTTP 200、同一工单、重放与诊断标志均成立，凭证字段必须完全省略。空值也违反规则。
3. 第 8 行重放依然声称成功，afterFirst 为 1，afterReplay 却为 2，ticket_delta 失败。若只检查响应或只数表里有几行，就无法可靠发现问题。第 7、8 行 userQuery 都是 unverified。只有第 1 行这样的可见组能用首次凭证验证用户查询。
4. [故障定位测试](../../engine/tests/test_handoff.py) 可用 `uv run --frozen pytest -q tests/test_handoff.py -k "observation or absent_write"` 单独运行。读取成功且增量为零会触发业务失败。提交后读取中断时，stage 停在 observe_commit，无法确定副作用，结果为执行异常。两种情况都不靠再次写入补救。
5. [行程核验](../../engine/evalgate/adapters/tourism.py) 先核天数，再对照模拟地图，用 ID 汇总访问日期。第 13 行两个 Museum 对应不同 ID。第 14 行 Harbour 和 Old Port 均指向 poi-1，冲突日期为第 1、2 天。第 15 行只有 Museum，无法判定是哪一个，故保留位置并报证据不足。

## 怎样扩展和排障

- [通用测试](../../engine/tests/test_core.py) 用 counter 注册第三种适配器。业务特有字段只在适配器内解释。观察值进入结果前须筛选，不能把异常文本、原始请求或凭证放进 facts。测试用标记串检查输出与日志。
- [样本测试](../../engine/tests/test_samples.py) 两次运行后排除耗时逐行比对。新增失败先看 caseKey、version 和 fixtureHash，再看 errorCode、stage 与失败规则。用量未知保留 null。固定样本未测实际并发吞吐。
- 面试口述题：丢包组为何可以判 PASS，却不能声称用户能查询工单？请说明只读观察与用户权限分别能证明什么。

用户确认 D01–D16 和验收范围。AI 负责实现、故障注入、运行与记录。用户独立复验待完成。全部故障为模拟，未对真实应用、模型表现或原有测试漏检下结论。
