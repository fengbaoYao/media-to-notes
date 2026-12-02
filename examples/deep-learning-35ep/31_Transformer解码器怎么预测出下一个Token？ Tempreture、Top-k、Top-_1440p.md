# 31 Transformer 解码器怎么预测出下一个 Token？Temperature、Top-k、Top-p 都是什么

> 合集：深度学习（共 35 集） ｜ 本集：31/35 ｜ 时长 30:35
> 来源：https://www.douyin.com/video/7679460024770399522
> 整理：按原讲解顺序重整 + 配图（原视频截图 24 张，网络图片 0 张）
> 说明：补充校正 temperature=0、Top-p 和 KV Cache 的边界，避免把常见实现说成唯一行为。

## 讲解导览

1. 【00:00】Encoder 输出 H 与 Decoder 的任务
2. 【02:01】逐 token 生成与序列长度变化
3. 【04:01】预测只读最新位置的输出
4. 【06:03】Masked Self-Attention 与因果掩码
5. 【08:04】残差归一化与 Cross-Attention
6. 【12:05】Decoder FFN 与层间堆叠
7. 【14:06】从隐藏表示到 logits 与概率
8. 【18:08】Temperature：调整分布尖锐程度
9. 【20:10】Top-k 与 Top-p 采样
10. 【22:10】训练并行，推理自回归
11. 【24:11】Batch、Padding 与 Padding Mask
12. 【26:12】Decoder 总结
13. 【28:13】进入 Mini Transformer 实作

---

## 1. Encoder 输出 H 与 Decoder 的任务

Encoder 将源序列编码为 $H\in\mathbb{R}^{S\times d_{model}}$。Encoder 可并行处理完整源输入。Decoder 在自回归推理中根据已生成目标前缀，并结合 $H$，逐步预测下一个 token。这里 $S$ 是源序列长度，目标长度记作 $T$，二者通常不同。

![图｜原视频截图 @00:00](attachments/31_0000.jpg)
*图1：Encoder 输出 H 与 Decoder 的任务，原视频 @00:00*

![图｜原视频截图 @00:11](attachments/31_0011.jpg)
*图2：Encoder 输出 H 与 Decoder 的任务，原视频 @00:11*

![图｜原视频截图 @02:06](attachments/31_0206.jpg)
*图3：Encoder 输出 H 与 Decoder 的任务，原视频 @02:06*

## 2. 逐 token 生成与序列长度变化

生成从 BOS（或模型约定的提示前缀）开始。每一步取当前 Decoder 状态映射到词表并得到下一个 token，再把它追加到前缀。目标序列长度逐步增长，直到 EOS、长度上限或其他停止条件。交叉注意力让 Decoder 查询源序列信息。

![图｜原视频截图 @02:27](attachments/31_0227.jpg)
*图4：逐 token 生成与序列长度变化，原视频 @02:27*

![图｜原视频截图 @04:16](attachments/31_0416.jpg)
*图5：逐 token 生成与序列长度变化，原视频 @04:16*

## 3. 预测只读最新位置的输出

每一步的最新位置表示已经经过目标前缀的因果自注意力，并通过交叉注意力读取 Encoder 表示。推理时通常只需用最新位置的 logits 选择下一个 token；若没有缓存而重算整段前缀，最后位置仍是预测所需位置。

![图｜原视频截图 @06:46](attachments/31_0646.jpg)
*图6：预测只读最新位置的输出，原视频 @06:46*

## 4. Masked Self-Attention 与因果掩码

Decoder 自注意力的 Q/K/V 来自目标侧表示。训练时目标序列整体已知，但位置 $t$ 不能读取 $t$ 之后的 token，因此在 Softmax 前对未来位置的分数加 $-\infty$（或等价极小值），使其权重为零。推理输入只有已生成前缀，天然没有未来 token，但实现仍须保持因果语义。

![图｜原视频截图 @08:10](attachments/31_0810.jpg)
*图7：Masked Self-Attention 与因果掩码，原视频 @08:10*

![图｜原视频截图 @10:02](attachments/31_1002.jpg)
*图8：Masked Self-Attention 与因果掩码，原视频 @10:02*

## 5. 残差归一化与 Cross-Attention

掩码自注意力后接残差与归一化（具体 Pre-LN/Post-LN 顺序取决于架构）。Cross-Attention 中 Query 来自 Decoder 当前表示，Key 与 Value 来自 Encoder 输出 $H$ 的投影。注意力公式结构相同，区别在于输入来源不同。推理时 Encoder 表示及其 K/V 投影可供各生成步复用。

![图｜原视频截图 @10:38](attachments/31_1038.jpg)
*图9：残差归一化与 Cross-Attention，原视频 @10:38*

![图｜原视频截图 @12:57](attachments/31_1257.jpg)
*图10：残差归一化与 Cross-Attention，原视频 @12:57*

![图｜原视频截图 @14:17](attachments/31_1417.jpg)
*图11：残差归一化与 Cross-Attention，原视频 @14:17*

## 6. Decoder FFN 与层间堆叠

交叉注意力融合源序列信息后，FFN 对每个目标位置分别做升维、非线性激活、降维；各位置共享 FFN 参数，但 FFN 本身不跨位置交换信息。Decoder 层堆叠并逐层更新目标表示；残差和归一化的具体位置看所采用架构。

![图｜原视频截图 @15:17](attachments/31_1517.jpg)
*图12：Decoder FFN 与层间堆叠，原视频 @15:17*

![图｜原视频截图 @16:12](attachments/31_1612.jpg)
*图13：Decoder FFN 与层间堆叠，原视频 @16:12*

## 7. 从隐藏表示到 logits 与概率

最终隐藏状态经线性映射得到词表维度的 logits（未归一化分数）。Softmax 把 logits 转成概率分布；它只产生分布，不负责挑选 token。选 token 由后续解码策略完成。词表很大时，每个位置仍会对应一组词表分数。

![图｜原视频截图 @16:33](attachments/31_1633.jpg)
*图14：从隐藏表示到 logits 与概率，原视频 @16:33*

![图｜原视频截图 @18:13](attachments/31_1813.jpg)
*图15：从隐藏表示到 logits 与概率，原视频 @18:13*

## 8. Temperature：调整分布尖锐程度

对 logits 除以正温度 $\tau$ 再做 Softmax：$p_i=\mathrm{softmax}(z_i/\tau)$。较低正温度让分布更尖锐，较高温度让分布更平缓；若只取 argmax，正温度不会改变最大 logit 的排序。许多接口把 temperature=0 特殊处理为贪心解码，但数学表达式本身在 $\tau=0$ 未定义，具体行为依 API。


Temperature 改变的是 Softmax 概率分布的尖锐程度：调低后，高分候选会更占优势，输出更稳定；调高后，各候选概率拉近，随机性增加。Top-k 则先只保留概率最高的 k 个候选再抽样。两者都是生成阶段选下一个 token 的策略，不会改变已经训练好的模型参数。

![图｜原视频截图 @18:51](attachments/31_1851.jpg)
*图16：Temperature：调整分布尖锐程度，原视频 @18:51*

![图｜原视频截图 @21:17](attachments/31_2117.jpg)
*图17：Temperature：调整分布尖锐程度，原视频 @21:17*

## 9. Top-k 与 Top-p 采样

Top-k 保留概率最高的 k 个候选并屏蔽其余 token；Top-p（nucleus sampling）按概率从高到低累加，保留累计概率达到阈值 p 所需的最小候选集合。之后可在保留集合中采样。temperature、top-k、top-p 可组合，具体处理顺序和边界规则取决于实现。若采样到 EOS，生成通常结束。

![图｜原视频截图 @21:51](attachments/31_2151.jpg)
*图18：Top-k 与 Top-p 采样，原视频 @21:51*

## 10. 训练并行，推理自回归

训练时使用右移后的目标序列作为 Decoder 输入（teacher forcing），因果掩码阻止偷看答案；因此可以一次并行计算多个目标位置。推理时下一个 token 尚未知，必须逐步生成。KV Cache 会在各 Decoder 层保存已生成前缀的 self-attention Key/Value，下一步通常只计算新位置的 Q/K/V 并追加缓存；Cross-Attention 的 Encoder K/V 也可复用。缓存是减少重复计算的机制，不会把自回归依赖消除。

![图｜原视频截图 @22:36](attachments/31_2236.jpg)
*图19：训练并行，推理自回归，原视频 @22:36*

![图｜原视频截图 @24:17](attachments/31_2417.jpg)
*图20：训练并行，推理自回归，原视频 @24:17*

## 11. Batch、Padding 与 Padding Mask

批训练会加入 batch 维。不同样本长度不一致时，通常 padding 到批内统一长度，并用 padding mask 忽略补齐位置。Padding mask 与因果 mask 解决不同问题：前者屏蔽无效补齐 token，后者屏蔽未来目标位置；真实实现常同时结合两者及其他约束。

![图｜原视频截图 @25:28](attachments/31_2528.jpg)
*图21：Batch、Padding 与 Padding Mask，原视频 @25:28*

![图｜原视频截图 @26:24](attachments/31_2624.jpg)
*图22：Batch、Padding 与 Padding Mask，原视频 @26:24*

## 12. Decoder 总结

Decoder 逐层使用 Masked Self-Attention 读取目标前缀，以 Cross-Attention 读取 Encoder 输出，再由 FFN 加工表示。最终 logits 经概率变换和解码策略选出 token，追加后继续循环。训练可并行计算已知目标位置；推理受自回归依赖限制而逐步生成。

![图｜原视频截图 @27:42](attachments/31_2742.jpg)
*图23：Decoder 总结，原视频 @27:42*

## 13. 进入 Mini Transformer 实作

下一集开始手写 Mini Transformer。实现时要区分训练与推理输入形状、因果与 padding mask、KV Cache 的更新，以及 logits 到采样策略的边界。

![图｜原视频截图 @30:13](attachments/31_3013.jpg)
*图24：进入 Mini Transformer 实作，原视频 @30:13*

---

## 训练与推理速查

| 项目 | 训练 | 自回归推理 |
|---|---|---|
| 目标序列 | 已知并右移作为输入 | 从 BOS/提示前缀开始，逐步追加 |
| Decoder 自注意力 | 因果 mask 后并行计算位置 | 当前前缀中生成最新位置 |
| 输出 | 可并行得到多个位置 logits | 每步选出下一个 token |
| KV Cache | 通常不需要用于整序列训练 | 缓存历史 self-attention K/V；Encoder K/V 可复用 |
| Padding | 批内变长样本常 padding 并加 mask | 依批处理和实现处理 |

## 名词速查

- **编码器输出 $H$**：源序列每个位置的上下文表示集合。
- **自回归生成**：每次预测下一个 token，并把新 token 接到前缀后继续生成。
- **因果掩码**：阻止位置访问未来 token 的注意力遮罩。
- **Cross-Attention**：解码器从编码器输出读取源信息的注意力层。
- **Logits**：Softmax 前每个候选 token 的未归一化分数。
- **Softmax**：把分数转换成总和为 1 的概率分布。
- **Temperature**：缩放 logits 的采样参数；低温通常使分布更尖锐。
- **Top-k**：只在概率最高的 k 个候选中采样。
- **Top-p**：保留累计概率达到阈值的候选集合再采样。
- **Teacher Forcing**：训练时把正确的上一个 token 作为下一步输入。
- **KV Cache**：缓存已生成位置的 Key/Value，减少重复计算。
- **Padding**：为批处理对齐长度而添加的占位 token。
- **Padding Mask**：标记并屏蔽 padding 位置，避免其参与有效计算。
