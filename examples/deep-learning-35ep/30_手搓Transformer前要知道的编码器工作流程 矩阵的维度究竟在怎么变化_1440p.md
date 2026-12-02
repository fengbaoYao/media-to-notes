# 30 手搓 Transformer 前要知道的编码器工作流程：矩阵维度究竟在怎么变化

> 合集：深度学习（共 35 集） ｜ 本集：30/35 ｜ 时长 23:42
> 来源：https://www.douyin.com/video/7678735419747388672
> 整理：按原讲解顺序重整 + 配图（原视频截图 19 张，网络图片 0 张）
> 说明：以原始 Transformer 的 Post-LN 作为讲解主线，并标明配置示例与常见实现差异。

## 讲解导览

1. 【00:01】Encoder 的输入：Embedding 加位置表示
2. 【02:02】Self-Attention 更新 token 表示
3. 【04:04】多头内部维度与输出形状
4. 【06:04】Add & Norm：残差与归一化顺序
5. 【08:07】残差连接与 LayerNorm 的作用边界
6. 【10:08】Position-wise FFN：升维、非线性、降维
7. 【12:09】一层 Encoder 的完整数据流
8. 【14:10】多层堆叠与上下文表示
9. 【18:13】Encoder 输出与 Decoder 的连接
10. 【20:14】本集总结与下一步

---

## 1. Encoder 的输入：Embedding 加位置表示

token ID 经 Embedding 成为向量，再加入位置表示，形成 $X^{(0)}\in\mathbb{R}^{n\times d_{model}}$。$n$ 是序列 token 数，$d_{model}$ 是每个 token 的表示宽度。以下沿用原论文示例 $d_{model}=512$；实际模型可取其他值。

![图｜原视频截图 @00:00](attachments/30_0000.jpg)
*图1：Encoder 的输入：Embedding 加位置表示，原视频 @00:00*

![图｜原视频截图 @00:43](attachments/30_0043.jpg)
*图2：Encoder 的输入：Embedding 加位置表示，原视频 @00:43*

![图｜原视频截图 @02:27](attachments/30_0227.jpg)
*图3：Encoder 的输入：Embedding 加位置表示，原视频 @02:27*

![图｜原视频截图 @03:02](attachments/30_0302.jpg)
*图4：Encoder 的输入：Embedding 加位置表示，原视频 @03:02*

## 2. Self-Attention 更新 token 表示

Encoder 的 Self-Attention 中 Q、K、V 都由当前序列表示投影得到。多头注意力跨位置汇集上下文信息，经过输出投影后形状回到 $n\times d_{model}$。每一行仍对应原序列的一个 token，但内容已融合上下文。

![图｜原视频截图 @04:06](attachments/30_0406.jpg)
*图5：Self-Attention 更新 token 表示，原视频 @04:06*

![图｜原视频截图 @05:07](attachments/30_0507.jpg)
*图6：Self-Attention 更新 token 表示，原视频 @05:07*

## 3. 多头内部维度与输出形状

若 $d_{model}=512$ 且头数 $h=8$，常见配置令每头宽度为 64。注意力在每头内部处理序列位置关系，拼接各头并做输出投影后回到 $n\times512$。中间的张量布局因实现而异，关键是拼接后的宽度与残差支路一致。


以 $d_{model}=512$、8 个 head 为例，每个 head 处理 64 维；8 个 head 的结果拼起来仍是 512 维，再经过输出投影。注意力改变的是每个 token 表示里汇入的上下文信息，序列长度和每个位置的模型宽度仍保持不变。

![图｜原视频截图 @06:12](attachments/30_0612.jpg)
*图7：多头内部维度与输出形状，原视频 @06:12*

## 4. Add & Norm：残差与归一化顺序

原始 Transformer 采用 Post-LN 子层结构：$Z=\mathrm{LayerNorm}(X+\mathrm{MHA}(X))$。残差支路保留子层输入并让子层学习增量；LayerNorm 对每个 token 的特征维度归一化，不在 token 之间交换信息。现代模型也有 Pre-LN 等常见变体，具体顺序要看架构。

![图｜原视频截图 @06:53](attachments/30_0653.jpg)
*图8：Add & Norm：残差与归一化顺序，原视频 @06:53*

![图｜原视频截图 @08:09](attachments/30_0809.jpg)
*图9：Add & Norm：残差与归一化顺序，原视频 @08:09*

## 5. 残差连接与 LayerNorm 的作用边界

残差为信息和梯度提供直接路径，有助于深层网络优化，但不能简化成“只需把参数设为零就能学恒等映射”这一种解释。LayerNorm 沿单个 token 的特征维度计算统计量，不负责跨 token 融合；跨位置的信息交换由注意力等模块完成。

![图｜原视频截图 @11:11](attachments/30_1111.jpg)
*图10：残差连接与 LayerNorm 的作用边界，原视频 @11:11*

## 6. Position-wise FFN：升维、非线性、降维

FFN 对每个 token 独立应用同一组参数，典型形式为 $\mathrm{FFN}(x)=W_2\,\sigma(W_1x+b_1)+b_2$。原始论文使用 ReLU，Base 配置由 512 扩展到 2048 再回到 512。FFN 在 token 内部加工特征，不负责 token 间信息交换。

![图｜原视频截图 @12:38](attachments/30_1238.jpg)
*图11：Position-wise FFN：升维、非线性、降维，原视频 @12:38*

![图｜原视频截图 @13:30](attachments/30_1330.jpg)
*图12：Position-wise FFN：升维、非线性、降维，原视频 @13:30*

## 7. 一层 Encoder 的完整数据流

按原论文 Post-LN 次序，一层可写为 $A=\mathrm{MHA}(X)$，$Z=\mathrm{LayerNorm}(X+A)$，$F=\mathrm{FFN}(Z)$，$Y=\mathrm{LayerNorm}(Z+F)$。Self-Attention 与 FFN 子层的输出经过残差、归一化后均回到 $n\times d_{model}$。

![图｜原视频截图 @15:04](attachments/30_1504.jpg)
*图13：一层 Encoder 的完整数据流，原视频 @15:04*

![图｜原视频截图 @15:22](attachments/30_1522.jpg)
*图14：一层 Encoder 的完整数据流，原视频 @15:22*

![图｜原视频截图 @18:13](attachments/30_1813.jpg)
*图15：一层 Encoder 的完整数据流，原视频 @18:13*

## 8. 多层堆叠与上下文表示

Encoder 将一层输出作为下一层输入；层与层通常有各自的注意力和 FFN 参数。输入 token 数不变时，每层输出保持 $n\times d_{model}$，但每行表示逐层整合更多上下文。原论文 Base 堆叠 6 层只是论文配置示例，并非所有模型都固定为 6 层。

![图｜原视频截图 @19:04](attachments/30_1904.jpg)
*图16：多层堆叠与上下文表示，原视频 @19:04*

![图｜原视频截图 @20:39](attachments/30_2039.jpg)
*图17：多层堆叠与上下文表示，原视频 @20:39*

## 9. Encoder 输出与 Decoder 的连接

Encoder 输出是按源序列位置排列的一组上下文向量，不是压缩成单个固定长度向量。Encoder–Decoder Transformer 中，Decoder Cross-Attention 的 K/V 从 Encoder 输出投影得到，Q 来自 Decoder 当前状态。

![图｜原视频截图 @20:54](attachments/30_2054.jpg)
*图18：Encoder 输出与 Decoder 的连接，原视频 @20:54*

## 10. 本集总结与下一步

Encoder 的主线是反复更新同一序列的表示：Self-Attention 在 token 间传递信息，FFN 对各 token 分别加工；残差与归一化围绕子层工作。层内临时张量会改变形状，但各 Encoder 层的输入输出通常保持 $n\times d_{model}$。下一集转向 Decoder。

![图｜原视频截图 @22:57](attachments/30_2257.jpg)
*图19：本集总结与下一步，原视频 @22:57*

---

## 维度速查

| 位置 | 典型形状 | 说明 |
|---|---:|---|
| Encoder 输入 | $n\times d_{model}$ | 每行一个 token 表示 |
| 单头内部表示 | $n\times d_k$ | 例如 Base 配置中 $512/8=64$ |
| 多头拼接与输出投影后 | $n\times d_{model}$ | 回到残差支路所需宽度 |
| FFN 第一线性层后 | $n\times d_{ff}$ | 例如 $512\to2048$ |
| FFN 第二线性层后 | $n\times d_{model}$ | 例如 $2048\to512$ |
| 每个 Encoder 层输出 | $n\times d_{model}$ | 序列长度与模型宽度保持 |

上表是原论文 Base 配置的形状示例。批处理实现通常还带 batch 维，张量轴顺序依框架而异。

## 名词速查

- **Encoder**：通过自注意力和 FFN 反复更新输入序列表示的模块。
- **Token ID**：词表中对应 token 的整数编号。
- **Embedding**：把 token ID 查表转换成可训练的稠密向量。
- **位置表示**：加入或作用于注意力计算的位置线索。
- **$n$**：当前序列中的 token 数量。
- **$d_{model}$**：Encoder 主干中每个 token 的表示宽度。
- **$d_k$**：单个注意力 head 中 Q/K 的特征宽度。
- **残差连接**：把子层输入加回子层输出，保留直接信息通路。
- **LayerNorm**：对特征维进行归一化，帮助稳定网络计算。
- **Post-LN**：先做子层变换和残差相加，再做 LayerNorm 的顺序。
- **Pre-LN**：先归一化子层输入，再做变换与残差相加的顺序。
- **Position-wise FFN**：对每个 token 独立使用同一组前馈网络参数。
- **Cross-Attention**：Query 来自解码器，Key/Value 通常来自编码器输出的注意力。
