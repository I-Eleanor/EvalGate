# 18｜从“调用成功”追到“业务写入”

1. 读[模板](../../web/public/trajectory.jsonl)第一行，用两种顺序手推 stock 与 authorize。两者完成后才可 reserve。
2. 在 [Worker](../../engine/evalgate/trajectory.py) 找到 completed 和 pending。前者控制依赖与冗余，后者记录仍未恢复的错误。对照 [Java](../../server/src/main/java/io/evalgate/catalog/Trajectory.java) 的独立检查。
3. 看[实测](../evidence/18/trajectory.jsonl)的 fabricated、missing、recovered。第一个有签名空账本，第二个没有可用签名，第三个有错误后重试和一笔写入。尝试解释为何结果各不相同。

口述题：两个 book 都返回 OK，独立账本有两行。若按成功调用次数计分会发生什么？从步骤 3、4 说明冗余调用、业务写入和质量门禁如何各自判定。

AI 主导设计、编码、故障定位、自动化验证与材料整理。用户给出目标、验收条件和边界。未记录本人独立复验或口述结果。
