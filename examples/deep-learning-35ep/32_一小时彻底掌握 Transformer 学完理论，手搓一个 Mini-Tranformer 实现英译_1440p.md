# 32 一小时彻底掌握 Transformer：手搓 Mini Transformer 实现英译中翻译器

> 合集：深度学习（共 35 集） ｜ 本集：32/35 ｜ 时长 56:12
> 来源：https://www.douyin.com/video/7684709038323502345
> 整理：按原讲解顺序重整 + 配图（原视频截图 50 张，网络图片 0 张）
> 说明：把代码演示与可泛化翻译能力区分开；本例为小样本、无批处理的教学实现。

## 讲解导览

1. 【00:00】Mini Transformer 的目标与简化范围
2. 【02:02】模块组成与运行环境
3. 【06:02】示例数据、Token 与词表
4. 【10:03】特殊 Token 与 Teacher Forcing
5. 【14:04】Embedding 与位置编码
6. 【24:09】因果掩码与注意力计算
7. 【28:11】Q/K/V 投影与多头形状
8. 【30:13】Encoder 层与 FFN
9. 【36:19】Decoder 层与 Cross-Attention
10. 【42:23】Mini Transformer 主体与投影输出
11. 【46:27】小数据训练与损失曲线
12. 【50:30】贪心生成与 EOS 停止
13. 【52:30】示例实现的边界与后续方向

---

## 1. Mini Transformer 的目标与简化范围

本集将此前的理论落到一个英译中 Mini Transformer。示例选择单句训练、CPU 与显式循环，目的是减少批处理张量操作，便于逐步看数据流；它用于说明原理，不是高效训练范式或可泛化的翻译系统。

![图｜原视频截图 @00:00](attachments/32_0000.jpg)
*图1：Mini Transformer 的目标与简化范围，原视频 @00:00*

![图｜原视频截图 @00:11](attachments/32_0011.jpg)
*图2：Mini Transformer 的目标与简化范围，原视频 @00:11*

## 2. 模块组成与运行环境

实现由输入处理、Encoder、Decoder 和输出投影组成，核心注意力部分手写，部分通用组件调用 PyTorch。视频示例将 $d_{model}=32$、头数设为 2、FFN 宽度 64、层数 2、最大位置长度 32，以降低演示计算量；这些是示例超参数，不是 Transformer 固定配置。

![图｜原视频截图 @02:11](attachments/32_0211.jpg)
*图3：模块组成与运行环境，原视频 @02:11*

![图｜原视频截图 @03:15](attachments/32_0315.jpg)
*图4：模块组成与运行环境，原视频 @03:15*

![图｜原视频截图 @04:30](attachments/32_0430.jpg)
*图5：模块组成与运行环境，原视频 @04:30*

![图｜原视频截图 @04:44](attachments/32_0444.jpg)
*图6：模块组成与运行环境，原视频 @04:44*

## 3. 示例数据、Token 与词表

演示数据只有少量英中句对，并用空格切分英文、按示例约定切分中文。Token ID 只是词表索引，不表示语义距离；Embedding 查表得到的向量才是可训练表示。示例分别构造源语言和目标语言词表，并假设推理输入中的词都在词表内。


这集的目标是做一个英译中 Mini Transformer。代码先把句子切成 token，建立词表并把 token 转为 ID；遇到未登录词或句首句尾时，还要用特殊 token 表示。数据例子不大，重点是让每一步张量形状和理论模块都能跑通。

![图｜原视频截图 @06:33](attachments/32_0633.jpg)
*图7：示例数据、Token 与词表，原视频 @06:33*

![图｜原视频截图 @07:09](attachments/32_0709.jpg)
*图8：示例数据、Token 与词表，原视频 @07:09*

![图｜原视频截图 @08:05](attachments/32_0805.jpg)
*图9：示例数据、Token 与词表，原视频 @08:05*

![图｜原视频截图 @09:01](attachments/32_0901.jpg)
*图10：示例数据、Token 与词表，原视频 @09:01*

## 4. 特殊 Token 与 Teacher Forcing

目标序列加入 BOS 与 EOS。训练 Decoder 输入使用带 BOS 的目标前缀，监督标签右移一位并去掉 BOS，让每个位置预测下一个 token；因果掩码保证不能读取未来标签。这个做法称为 Teacher Forcing。视频的简化示例没有完整处理 Unknown 与 Padding。

![图｜原视频截图 @10:31](attachments/32_1031.jpg)
*图11：特殊 Token 与 Teacher Forcing，原视频 @10:31*

![图｜原视频截图 @11:55](attachments/32_1155.jpg)
*图12：特殊 Token 与 Teacher Forcing，原视频 @11:55*

![图｜原视频截图 @13:09](attachments/32_1309.jpg)
*图13：特殊 Token 与 Teacher Forcing，原视频 @13:09*

![图｜原视频截图 @13:20](attachments/32_1320.jpg)
*图14：特殊 Token 与 Teacher Forcing，原视频 @13:20*

![图｜原视频截图 @14:21](attachments/32_1421.jpg)
*图15：特殊 Token 与 Teacher Forcing，原视频 @14:21*

## 5. Embedding 与位置编码

Token ID 用作 Embedding 表的行索引，取出 $d_{model}$ 维向量后，加上同宽的位置向量，得到送入 Encoder/Decoder 的表示。正弦位置编码可预先计算并注册为不参与梯度更新的 buffer；它与可训练的 Token Embedding 不同。位置向量的维度必须与表示宽度匹配。

![图｜原视频截图 @16:32](attachments/32_1632.jpg)
*图16：Embedding 与位置编码，原视频 @16:32*

![图｜原视频截图 @19:09](attachments/32_1909.jpg)
*图17：Embedding 与位置编码，原视频 @19:09*

![图｜原视频截图 @21:38](attachments/32_2138.jpg)
*图18：Embedding 与位置编码，原视频 @21:38*

![图｜原视频截图 @22:50](attachments/32_2250.jpg)
*图19：Embedding 与位置编码，原视频 @22:50*

![图｜原视频截图 @24:10](attachments/32_2410.jpg)
*图20：Embedding 与位置编码，原视频 @24:10*

![图｜原视频截图 @25:52](attachments/32_2552.jpg)
*图21：Embedding 与位置编码，原视频 @25:52*

![图｜原视频截图 @26:38](attachments/32_2638.jpg)
*图22：Embedding 与位置编码，原视频 @26:38*

## 6. 因果掩码与注意力计算

Scaled Dot-Product Attention 先以 $QK^T/\sqrt{d_k}$ 计算分数，再加掩码并沿 Key 位置做 Softmax，最后加权汇总 V。Decoder 的因果掩码屏蔽当前位置之后的目标位置。Encoder–Decoder 示例没有批次补齐，因此未展示 Padding Mask；实际批处理通常还需把 padding mask 与因果约束正确组合。

![图｜原视频截图 @27:51](attachments/32_2751.jpg)
*图23：因果掩码与注意力计算，原视频 @27:51*

![图｜原视频截图 @28:42](attachments/32_2842.jpg)
*图24：因果掩码与注意力计算，原视频 @28:42*

## 7. Q/K/V 投影与多头形状

Q、K、V 由输入的线性投影得到。多头实现把 $d_{model}$ 拆成多个 head 的表示宽度，分别计算注意力，再拼接并投影回 $d_{model}$，以便残差相加。实现中要确认 head 数能整除 $d_{model}$，并持续区分 batch、序列长度与特征维度。

![图｜原视频截图 @30:12](attachments/32_3012.jpg)
*图25：Q/K/V 投影与多头形状，原视频 @30:12*

![图｜原视频截图 @30:54](attachments/32_3054.jpg)
*图26：Q/K/V 投影与多头形状，原视频 @30:54*

## 8. Encoder 层与 FFN

Encoder 层依次用多头自注意力让 token 间交换信息，再用 Position-wise FFN 对每个位置分别做升维、激活、降维；残差与 LayerNorm 围绕子层稳定表示。各层之间传递更新后的序列表示，通常保持 $n\times d_{model}$。图中线性层、激活与残差支路对应此前学过的架构。

![图｜原视频截图 @31:21](attachments/32_3121.jpg)
*图27：Encoder 层与 FFN，原视频 @31:21*

![图｜原视频截图 @32:36](attachments/32_3236.jpg)
*图28：Encoder 层与 FFN，原视频 @32:36*

![图｜原视频截图 @33:11](attachments/32_3311.jpg)
*图29：Encoder 层与 FFN，原视频 @33:11*

![图｜原视频截图 @34:22](attachments/32_3422.jpg)
*图30：Encoder 层与 FFN，原视频 @34:22*

![图｜原视频截图 @34:40](attachments/32_3440.jpg)
*图31：Encoder 层与 FFN，原视频 @34:40*

![图｜原视频截图 @36:25](attachments/32_3625.jpg)
*图32：Encoder 层与 FFN，原视频 @36:25*

## 9. Decoder 层与 Cross-Attention

Decoder 先做带因果掩码的目标自注意力，再以 Decoder 表示为 Q、Encoder 输出投影为 K/V 做 Cross-Attention，之后经过 FFN。各注意力和 FFN 子层后按所选架构添加残差与归一化。源序列 Encoder 输出可供目标各步查询。

![图｜原视频截图 @37:18](attachments/32_3718.jpg)
*图33：Decoder 层与 Cross-Attention，原视频 @37:18*

![图｜原视频截图 @38:21](attachments/32_3821.jpg)
*图34：Decoder 层与 Cross-Attention，原视频 @38:21*

![图｜原视频截图 @38:53](attachments/32_3853.jpg)
*图35：Decoder 层与 Cross-Attention，原视频 @38:53*

![图｜原视频截图 @40:33](attachments/32_4033.jpg)
*图36：Decoder 层与 Cross-Attention，原视频 @40:33*

![图｜原视频截图 @40:48](attachments/32_4048.jpg)
*图37：Decoder 层与 Cross-Attention，原视频 @40:48*

## 10. Mini Transformer 主体与投影输出

整体模型把 Source 送入 Encoder，把目标前缀与 Encoder 输出送入 Decoder，最后将 Decoder 隐藏表示线性映射到目标词表得到 logits。词表维度决定每个位置输出分数的数量；如何从 logits 选 token 属于解码策略。

![图｜原视频截图 @42:45](attachments/32_4245.jpg)
*图38：Mini Transformer 主体与投影输出，原视频 @42:45*

![图｜原视频截图 @43:02](attachments/32_4302.jpg)
*图39：Mini Transformer 主体与投影输出，原视频 @43:02*

![图｜原视频截图 @44:30](attachments/32_4430.jpg)
*图40：Mini Transformer 主体与投影输出，原视频 @44:30*

## 11. 小数据训练与损失曲线

示例使用交叉熵和优化器训练极少量句对，并逐轮更新参数。少样本很快拟合只是演示数据上的现象，不能说明模型具备泛化翻译能力。准确评估需要独立测试数据、合适指标和更真实的语料；本笔记不把演示结果当成产品能力。

![图｜原视频截图 @45:26](attachments/32_4526.jpg)
*图41：小数据训练与损失曲线，原视频 @45:26*

![图｜原视频截图 @46:28](attachments/32_4628.jpg)
*图42：小数据训练与损失曲线，原视频 @46:28*

![图｜原视频截图 @46:40](attachments/32_4640.jpg)
*图43：小数据训练与损失曲线，原视频 @46:40*

![图｜原视频截图 @48:40](attachments/32_4840.jpg)
*图44：小数据训练与损失曲线，原视频 @48:40*

![图｜原视频截图 @49:01](attachments/32_4901.jpg)
*图45：小数据训练与损失曲线，原视频 @49:01*

## 12. 贪心生成与 EOS 停止

推理时先编码源句，再以 BOS 初始化前缀，每次取最后位置 logits 的最大项（贪心策略），追加 token；生成 EOS 或达到最大长度时停止。视频演示对完整前缀反复前向计算，便于讲解但重复计算较多。

![图｜原视频截图 @50:57](attachments/32_5057.jpg)
*图46：贪心生成与 EOS 停止，原视频 @50:57*

![图｜原视频截图 @51:29](attachments/32_5129.jpg)
*图47：贪心生成与 EOS 停止，原视频 @51:29*

## 13. 示例实现的边界与后续方向

这个示例刻意省略批处理、Padding Mask、GPU/MPS 向量化与 KV Cache；推理时重算已生成前缀，因此不是高效推理实现。它适合逐步核对 Transformer 模块，不应据此推断真实模型只需少量样本或简单空格分词就能翻译。接下来将比较 Encoder–Decoder 与 Decoder-only 等架构。

![图｜原视频截图 @52:51](attachments/32_5251.jpg)
*图48：示例实现的边界与后续方向，原视频 @52:51*

![图｜原视频截图 @54:40](attachments/32_5440.jpg)
*图49：示例实现的边界与后续方向，原视频 @54:40*

![图｜原视频截图 @54:51](attachments/32_5451.jpg)
*图50：示例实现的边界与后续方向，原视频 @54:51*

---

## 张量与训练流程速查

| 部分 | 输入 / 输出 | 关注点 |
|---|---|---|
| 文本预处理 | 文本 → Token → Token ID | 词表索引不是语义向量 |
| 输入表示 | ID → Embedding + Position | 两者宽度为 $d_{model}$ |
| Encoder | $S\times d_{model}$ → 同形状上下文表示 | Self-Attention + FFN |
| Decoder 训练 | 右移目标输入 → 各位置 logits | Teacher Forcing + 因果掩码 |
| Decoder 推理 | BOS/前缀 → 下一 Token | 逐步生成至 EOS/长度上限 |
| 输出层 | 隐藏向量 → 目标词表 logits | 贪心只是本例采用的一种策略 |

## 补充阅读

- Vaswani et al., [Attention Is All You Need](https://arxiv.org/abs/1706.03762)：Transformer 原始架构。
- [PyTorch `nn.Transformer` 文档](https://pytorch.org/docs/stable/generated/torch.nn.Transformer.html)：批处理、Mask 与 Transformer 模块接口参考。

## 名词速查

- **Token**：分词器切分文本得到的基本符号单位，不一定等于一个词。
- **词表**：模型可识别 token 的集合。
- **Token ID**：词表中 token 对应的整数索引。
- **Embedding**：把 token ID 映射为稠密向量的可学习查找表。
- **BOS / EOS**：分别表示序列开始和结束的特殊 token。
- **Teacher Forcing**：训练解码器时使用真实前序 token 作为输入。
- **位置编码**：向表示中加入序列顺序信息的方法。
- **因果掩码**：确保自回归位置只能读取当前位置及以前的信息。
- **Padding Mask**：使批次补齐用的占位 token 不影响模型计算。
- **Q / K / V**：Query 提出匹配需求，Key 参与匹配，Value 提供加权汇总内容。
- **Multi-Head Attention**：多个注意力 head 并行处理后再合并的机制。
- **Encoder**：用自注意力编码输入序列上下文的模块。
- **Decoder**：根据已生成前缀和可选源信息逐步生成输出的模块。
- **FFN**：逐 token 应用的前馈变换网络。
- **Logits**：输出层对每个词表 token 给出的原始分数。
- **贪心解码**：每一步直接选概率最大的 token。
- **KV Cache**：缓存过去注意力的 K/V 表示以加快生成。
