# 26 Transformer 第一课：整体架构

> 合集：深度学习（共 35 集） ｜ 本集：26/35 ｜ 时长 30 分钟
> 来源：https://www.douyin.com/video/7671651067133807924
> 整理：按原讲解顺序重整 + 配图（原视频截图 25 张，网络图片 0 张）
> 说明：知识点按视频顺序整理；`> **扩展**` 段落为模型补充，非原视频内容。

## 讲解导览

1. 【00:00】Transformer 的提出与学习路线
2. 【02:02】Encoder–Decoder 整体数据流
3. 【04:02】Embedding 与位置编码
4. 【06:04】Encoder Self-Attention 并行建模
5. 【08:05】Scaled Dot-Product Attention
6. 【10:07】Multi-Head Attention
7. 【12:08】Add & Norm：残差和归一化
8. 【14:11】Position-wise FFN
9. 【16:12】Decoder Masked Self-Attention
10. 【18:13】Decoder Cross-Attention
11. 【20:16】三种注意力放在一起比较
12. 【22:18】Logits 与 token 概率
13. 【24:18】训练并行与生成串行
14. 【26:21】复盘完整 Encoder 与 Decoder
15. 【28:22】Transformer 带来的变化

---

## 1. Transformer 的提出与学习路线

Transformer 的整体架构由 Vaswani 等人在 2017 年的 *Attention Is All You Need* 提出，最初用于机器翻译这类 Seq2Seq 任务。它结合序列嵌入、注意力、残差连接、归一化和前馈网络等已有思想，并把自注意力放到架构核心。本集先沿数据流看整体，具体模块之后再逐个展开。

![图｜原视频截图 @00:00](attachments/26_0000.jpg)
*图1：Transformer 的提出与学习路线对应的整体结构或数据流画面*

![图｜原视频截图 @00:51](attachments/26_0051.jpg)
*图2：Transformer 的提出与学习路线对应的整体结构或数据流画面*

## 2. Encoder–Decoder 整体数据流

总体上，左侧 Encoder 读取源序列，生成供 Decoder 查询的表示；右侧 Decoder 读取已生成的目标前缀，并结合 Encoder 输出预测下一个 token。Decoder 最终隐藏表示经线性层投影到目标词表得到 logits，再经 Softmax 可解释为概率。


翻译任务能看出 Encoder 和 Decoder 各自做什么：Encoder 一次读完源句，产出带上下文的表示；Decoder 读取这些表示和已经生成的目标词，逐步预测后续译词。训练时目标序列可并行输入，生成时则要一步步往后走。

![图｜原视频截图 @02:33](attachments/26_0233.jpg)
*图3：Encoder–Decoder 整体数据流对应的整体结构或数据流画面*

![图｜原视频截图 @02:43](attachments/26_0243.jpg)
*图4：Encoder–Decoder 整体数据流对应的整体结构或数据流画面*


### Transformer 总体结构

Transformer 总体结构：左侧编码输入，右侧自回归生成，解码器同时使用因果自注意力与跨注意力。

![Transformer 总体结构](attachments/web_transformer_full_architecture.png)

来源：[Wikimedia Commons 文件页](https://commons.wikimedia.org/wiki/File:Transformer,_full_architecture.png)；作者：Daniel Voigt Godoy；许可：[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
## 3. Embedding 与位置编码

输入 token ID 先经 Embedding 变成 $d_{model}$ 维向量。因为自注意力并不天然包含先后顺序，Transformer 还加入位置表示；原论文将位置编码与 token embedding 相加，再送入网络。编码器与解码器的目标端都需要能表达位置信息。

![图｜原视频截图 @05:33](attachments/26_0533.jpg)
*图5：Embedding 与位置编码对应的整体结构或数据流画面*

## 4. Encoder Self-Attention 并行建模

Encoder 层首先使用多头自注意力：每个位置由自身表示生成 Query，并与同一源序列各位置的 Key 匹配，随后按权重汇总 Value。这样一个 token 能直接访问远处 token 的表示，而不用等待 RNN 逐步传递状态。位置本身的信息仍由位置编码等机制提供。

![图｜原视频截图 @06:29](attachments/26_0629.jpg)
*图6：Encoder Self-Attention 并行建模对应的整体结构或数据流画面*

![图｜原视频截图 @06:57](attachments/26_0657.jpg)
*图7：Encoder Self-Attention 并行建模对应的整体结构或数据流画面*

## 5. Scaled Dot-Product Attention

缩放点积注意力可写为 $\mathrm{softmax}(QK^T/\sqrt{d_k})V$。先计算 Query 与 Key 的点积，再按 $\sqrt{d_k}$ 缩放，沿允许访问的位置做 Softmax，最后对 Value 加权求和。Encoder 通常可关注整个输入；Decoder 自注意力会用因果 mask 屏蔽未来位置。

![图｜原视频截图 @08:24](attachments/26_0824.jpg)
*图8：Scaled Dot-Product Attention对应的整体结构或数据流画面*

![图｜原视频截图 @08:36](attachments/26_0836.jpg)
*图9：Scaled Dot-Product Attention对应的整体结构或数据流画面*

## 6. Multi-Head Attention

Multi-Head Attention 将输入投影到多个子空间，平行计算多个注意力头，将结果拼接后再做线性投影融合。多个 head 能学习不同关系模式，但不保证每个头都有简单、稳定的人类可读解释。原论文 base 配置堆叠 6 个 Encoder 层与 6 个 Decoder 层，每个注意力模块 8 个头。

![图｜原视频截图 @10:13](attachments/26_1013.jpg)
*图10：Multi-Head Attention对应的整体结构或数据流画面*

![图｜原视频截图 @11:19](attachments/26_1119.jpg)
*图11：Multi-Head Attention对应的整体结构或数据流画面*

## 7. Add & Norm：残差和归一化

子层输出经 Dropout 后与子层输入做残差相加，再经过 LayerNorm。原论文使用 Post-LN 形式：$\mathrm{LayerNorm}(x+\mathrm{Sublayer}(x))$。后续 Transformer 也常用 Pre-LN 等变体；阅读实现时要看清残差与归一化的具体顺序。

![图｜原视频截图 @12:53](attachments/26_1253.jpg)
*图12：Add & Norm：残差和归一化对应的整体结构或数据流画面*

## 8. Position-wise FFN

前馈网络（FFN）对每个 token 的表示独立应用两层线性变换，中间加入 ReLU：$\mathrm{FFN}(x)=\max(0,xW_1+b_1)W_2+b_2$。维度先从 $d_{model}$ 扩到 $d_{ff}$，再投影回 $d_{model}$；原论文 base 为 512→2048→512。Attention 混合不同 token 的信息，FFN 进一步加工各位置表示。

![图｜原视频截图 @14:27](attachments/26_1427.jpg)
*图13：Position-wise FFN对应的整体结构或数据流画面*

![图｜原视频截图 @15:56](attachments/26_1556.jpg)
*图14：Position-wise FFN对应的整体结构或数据流画面*

## 9. Decoder Masked Self-Attention

Decoder 的第一种注意力是 masked self-attention。训练时目标序列整体已知且常用 teacher forcing，但预测位置 $t$ 只能访问位置 $\leq t$ 的目标信息。因果掩码使未来位置分数不可参与 Softmax，从而避免模型训练时直接偷看答案。多个位置仍能在同一层并行计算。

![图｜原视频截图 @16:55](attachments/26_1655.jpg)
*图15：Decoder Masked Self-Attention对应的整体结构或数据流画面*

![图｜原视频截图 @17:49](attachments/26_1749.jpg)
*图16：Decoder Masked Self-Attention对应的整体结构或数据流画面*

## 10. Decoder Cross-Attention

Decoder 接下来通过 Encoder–Decoder Attention（也称 cross-attention）访问源序列。当前 Decoder 表示产生 Q，Encoder 的各位置输出产生 K 和 V，注意力权重让目标端按需读取源文内容。它和 self-attention 使用相似计算，只是 Q 与 K/V 的来源不同。

![图｜原视频截图 @18:42](attachments/26_1842.jpg)
*图17：Decoder Cross-Attention对应的整体结构或数据流画面*

![图｜原视频截图 @19:31](attachments/26_1931.jpg)
*图18：Decoder Cross-Attention对应的整体结构或数据流画面*

## 11. 三种注意力放在一起比较

三种注意力可以通过 Q/K/V 来源和 mask 区分：Encoder self-attention 的三者来自源序列、通常无因果遮罩；Decoder masked self-attention 的三者来自目标序列并遮未来；cross-attention 的 Q 来自目标侧，K/V 来自 Encoder。

![图｜原视频截图 @20:54](attachments/26_2054.jpg)
*图19：三种注意力放在一起比较对应的整体结构或数据流画面*

![图｜原视频截图 @21:41](attachments/26_2141.jpg)
*图20：三种注意力放在一起比较对应的整体结构或数据流画面*

## 12. Logits 与 token 概率

Decoder 堆叠结束后，线性层把每个位置隐藏表示投影到目标词表大小，得到 logits。Softmax 给出下一个 token 的分布；训练损失通常直接以 logits 计算。推理时按解码策略选择 token，将其接回前缀继续生成直到 EOS 或长度上限。

![图｜原视频截图 @22:26](attachments/26_2226.jpg)
*图21：Logits 与 token 概率对应的整体结构或数据流画面*

![图｜原视频截图 @23:36](attachments/26_2336.jpg)
*图22：Logits 与 token 概率对应的整体结构或数据流画面*

## 13. 训练并行与生成串行

“Transformer 可以并行”主要说训练阶段：源句各位置以及 teacher-forcing 目标的多个位置可并行做矩阵计算。自回归推理时，未来 token 尚未生成，仍要逐 token 产生结果。因此它去掉了 RNN 的训练时序依赖，但没有取消生成过程的先后关系。

![图｜原视频截图 @24:34](attachments/26_2434.jpg)
*图23：训练并行与生成串行对应的整体结构或数据流画面*

## 14. 复盘完整 Encoder 与 Decoder

整体数据流再串一次：源 token 经 Embedding 和位置表示进入 N 层 Encoder，每层由 self-attention 与 FFN 组成并配残差和归一化。目标前缀进入 N 层 Decoder，每层包括 masked self-attention、cross-attention 和 FFN；最后 Linear/Softmax 给出下一 token。

![图｜原视频截图 @26:28](attachments/26_2628.jpg)
*图24：复盘完整 Encoder 与 Decoder对应的整体结构或数据流画面*

![图｜原视频截图 @28:04](attachments/26_2804.jpg)
*图25：复盘完整 Encoder 与 Decoder对应的整体结构或数据流画面*

## 15. Transformer 带来的变化

Transformer 保留了 Encoder–Decoder 任务框架和 Attention 按需读取信息的思路，改变了序列位置间的信息传递方式：自注意力让不同位置可直接关联，并支持训练并行。代价是全注意力需计算位置间两两关系，序列很长时计算和内存成本会上升。下一集会细看自注意力内部如何计算。

---

## 延伸阅读

- [Attention Is All You Need（Vaswani et al., 2017）](https://arxiv.org/abs/1706.03762)


## 名词速查

- **Embedding**：把离散 token ID 映射成向量。
- **位置编码**：向表示中加入序列位置信息的方法。
- **Encoder**：将源序列转换为上下文表示的模块。
- **Decoder**：根据目标前缀和 Encoder 表示生成目标 token 的模块。
- **自注意力**：Q、K、V 都来自同一序列的注意力。
- **因果掩码**：限制目标位置不访问未来 token 的遮罩。
- **Cross-Attention**：Q 来自 Decoder，K/V 来自 Encoder 的注意力。
- **Multi-Head Attention**：多个投影子空间并行计算注意力再融合。
- **残差连接**：将子层输入加回子层输出的连接。
- **LayerNorm**：按样本特征维进行归一化。
- **FFN**：逐 token 执行的前馈网络子层。
- **logits**：Softmax 前的词表分数。
