# rag-v1｜双侧排名回放与 support-v1

## 版本与边界

沿用 [http-v1](../docs/HTTP-09.md) 的目标白名单、隔离、请求上限 4096 字节、响应上限 16384 字节、NEVER、队列 v1 和 [metrics-v2](metrics-v2.md) 的规范 JSON、签名与脱敏要求。预览、发布和套件 rulesVersion 均为 rag-v1。协议与数据集版本一起冻结。只接受数据，不解释脚本或请求用户提供的地址。

[手算模板](../web/public/rag.jsonl)和[脱敏历史样本](../web/public/archive.jsonl)每行含 caseKey、severity、input、expected。只允许以下结构。

- input 必填 source（来源版本或分段摘要）、depth（1–32 的存档深度）、left 和 right（同一个查询的两侧排名，长度 0 至 depth）。标识符区分大小写，ASCII 字母开头，其后只接受字母数字、下划线和短横线，总长 1–24，符合脱敏限制。按原始顺序保存重复项。两侧共同使用一套文档 ID。
- 语义场景额外同时填写 question、reference、leftAnswer、rightAnswer。与 source 同为 metrics-v2 非空脱敏文本，最长 128 字符。reference 为独立提供的标准依据，不能由回答者指定。纯检索不填写这四项。
- expected 仅有 k（1 至 depth 的整数）与 relevant（0–32 个唯一文档 ID）。空数组表示无标注。未知字段、错误类型、超深排名、K 超过存档深度、重复标签均拒绝。已知只存 Top 3 时不能请求 Top 5。结果少于 K 视为实际返回不足，不补齐。数据提供者负责声明真实深度、同一检索单位和可比版本。

## 判定与分母

按 K 和版本分组，每对每次重复各计一次。设 G 为相关集合，H 为原始前 K 位与 G 的交集，R 为首个相关文档的位置（从 1 开始）。先截断，后按文档记首次命中。hit 断言保存 actual 的 k、total（|G|）、hits（H 中各文档首次位置，升序）、first（R 或 0）。以原始整数保留精确分数。

| 统计量 | 每条有标注且证据有效的执行 |
|---|---|
| Hit@K | H 非空为 1，否则 0 |
| Recall@K | 命中文档数除以相关文档数 |
| MRR@K | 命中为 1/R，否则 0。仅在存档窗口内取倒数排名 |

三项均按查询宏平均，界面只在最终展示保留四位。已标注空排名计三个零。计划数等于有效分母加无标注数加有标注但缺证数，空分母显示横线。业务失败、弃权仍计有证排名。无标注的 hit 保守记 false，不推断检索错误，不纳入均值。原始排名与命中索引可独立复核。无证据时禁止用 0 冒充有效分数。

## 签名与离线裁判

受信回放端收到 protocol、deployment（left 或 right）、input。仅限受信网络，双侧输入均可见，不用于盲测。回复只含 protocol、deployment、receipt、proof、output。output 仅含对应原始 ranking，语义场景增加 judge，紧凑 UTF-8 不超过 4096 字节。签名使用独立 EG_OBSERVER_KEY，载荷如下。

```json
["rag-v1","deployment","receipt","attemptId","inputHash",{"ranking":["A"]}]
```

judge 严格返回 rubric、score、reason、quote。rubric 固定 support-v1。quote 必须等于完整 reference，reason 为受控依据类别。评分接口仅收问题、依据和回答，不接收预期分、人工标签、业务结论或可执行指令。模拟器按完全相等、前缀、固定弃权文本与其余文本分支检验协议，不能识别自由改写。

| score | reason | 量表 |
|---|---|---|
| 2 | complete | 完整且有依据 |
| 1 | partial | 有依据但不完整 |
| 0 | unsupported | 不受支持或冲突 |
| "A" | insufficient | 无法可靠判断，弃权 |

仅整数 2 通过 support。合法弃权保留原文与依据，断言不通过。布尔值、浮点、错配理由、越界、引用不符、缺项、额外字段或缺签名按证据不足处理，异常不带断言与证据。格式合法但签名错误的回调拒收。Java 核对身份、输入与预期摘要、验签后独立比对排名与原快照、重算断言并检查引用（receipt 加 #/output/ranking 或 #/output/judge）。hit 与 support 同时满足才算执行通过。签名只绑定本次回放，不能验证历史来源、语义真伪或业务副作用。gate-v2 追加 ARCHIVE_REPLAY，保留新增关键失败 BLOCK 优先级，其余 REVIEW。不得把回放结果作为线上放行凭证。
