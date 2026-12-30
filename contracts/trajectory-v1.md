# trajectory-v1｜有依赖的工具目标与独立写入观测

沿用 http-v1 的目标白名单、隔离头、请求与响应限制、NEVER 和队列 v1。套件 rulesVersion、请求及成功响应的 protocol 均为 trajectory-v1。只向受信观测端发送 deployment、protocol、input。禁止传递规则、执行上传的代码或由被测方提供评分。旧协议不自动升级或降级。

## 数据集

按[工作台模板](../web/public/trajectory.jsonl)上传 UTF-8 JSONL。预览和发布指定 rulesVersion=trajectory-v1。每行仅 caseKey、severity、input、expected，沿用[版本规则](../docs/DATASETS-16.md)。input、args、values 为 [metrics-v2](metrics-v2.md) 的平面脱敏标量对象，各 1–8 个键。目标名和工具名采用相同的受限字段名语法。以下为一个 expected。

```json
{
  "goals": {
    "stock": {"tools":["lookup","cache"], "args":{"item":42}, "after":[]},
    "authorize": {"tools":["approve"], "args":{"item":42}, "after":[]},
    "reserve": {"tools":["book"], "args":{"item":42}, "after":["stock","authorize"]}
  },
  "write":"reserve",
  "values":{"item":42}
}
```

goals 含 1–8 个必需目标。每个目标列出 1–4 个等价工具，工具名全图唯一。after 是无重复的前置目标列表，拒绝悬空引用、自环及依赖环。write 指定一个写目标，values 描述本次隔离范围应有的唯一一行。参数和写入均按完整对象比较，布尔与整数不同。此版适合单笔新增业务，暂不表达可选分支、多笔预期、删除或补偿。

## 受信观测与防伪

成功响应仅 protocol、deployment、receipt、proof、output。receipt 等于本次 Idempotency-Key。签名按 [metrics-v2](metrics-v2.md) 的规范 JSON 与密钥约束，载荷首元素改为 trajectory-v1。

```text
["trajectory-v1",deployment,receipt,X-Attempt-Id字符串,SHA256(input规范编码),output]
```

output 紧凑 UTF-8 最多 12288 字节，严格包含两个数组，分别最多 32 项，不允许截断。示例展示另一条有效路径。

```json
{
  "steps":[
    {"tool":"approve","args":{"item":42},"status":"OK"},
    {"tool":"cache","args":{"item":42},"status":"OK"},
    {"tool":"book","args":{"item":42},"status":"OK"}
  ],
  "writes":[{"step":3,"values":{"item":42}}]
}
```

steps 为工具端按调用顺序记录的事件，status 仅 OK 或 ERROR。writes 必须从同一隔离范围的独立只读业务源读取，按提交顺序保留重复行，step 是关联调用的 1 起始序号，须在范围内。观测端需确认范围初始为空、事件完整且业务已收尾，无法确认时拒绝签名。两个空数组表示已确认无活动，缺字段或读取失败表示缺证。不得将 Agent 的文字、函数返回成功或写入请求本身转换为持久化记录。共享密钥只交给 Java 与受信观测端。签名不能弥补事实源不可信。

## 六项判定

每个有完整证据的执行产生六条断言。按数组顺序扫描。工具属于某目标且参数正确、状态 OK 时记录该目标已成功。先后依赖单独核算，后补前置不能消除已发生的违规。

| rule | 失败条件及定位 |
|---|---|
| selection | 调用了未知工具或存在从未尝试的目标。记录未知步骤及字典序 missing |
| arguments | 已知工具实参和目标 args 不同，记录所有错参步骤 |
| dependencies | 调用时仍有前置目标未成功。每次违规都保留 |
| redundancy | 在同一目标已成功后再次调用其任一工具。失败后重试允许 |
| recovery | ERROR 未被同目标后续正确成功调用恢复。未知工具报错不能恢复，记录未恢复的原错误步骤 |
| effects | 写入不恰为一笔、值不符或关联工具不属于 write。列出异常写入的关联步骤，零写入列出写目标的尝试步骤 |

expected 为 {"violations":0} 或写目标的 {write,values}。actual.steps 为全部违规步骤号，selection 另含 missing，effects 另含 count。evidenceRef 为 receipt 拼接 #/output/steps 与首个违规步骤的零起始数组下标，如 #/output/steps/2。无对应步骤时定位整个数组，effects 始终定位 #/output/writes。结合尝试的 expected 和 facts.output 复核。

Java 先核对快照身份、摘要、部署、回执和签名，再逐项重算，结果、引用、数量必须一致。全通过为 PASS，其余 BUSINESS_FAIL。缺证按执行异常清空断言和证据，非法签名回调拒收，租约规则沿用旧版。报告按最终尝试计数。每侧每项计划分母是全部配对数，已核验为有布尔结果的数量，缺证为计划减已核验。恢复项衡量是否仍有未恢复错误，包含从未报错的执行。门禁继续使用 gate-v2。
