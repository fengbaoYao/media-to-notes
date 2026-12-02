# 34 一小时手搓现代 GPT：RoPE、Pre-Norm、RMSNorm、SwiGLU 与字符级诗歌生成

> 合集：深度学习（共 35 集） ｜ 本集：34/35 ｜ 时长 01:04:57
> 来源：https://www.douyin.com/video/7690511248131230995
> 整理：按原讲解顺序重整 + 配图（原视频截图 47 张，网络图片 0 张）
> 说明：把现代架构选项与统一标准区分开，并标明字符级小样本演示的能力边界。

## 讲解导览

1. 【00:00】GPT Block：Decoder-only 主干
2. 【02:00】本集讨论的现代化改动
3. 【04:03】训练目标：让前缀预测下一个字符
4. 【12:06】超参数、诗歌数据与词表
5. 【14:06】特殊字符、Teacher Forcing 与 Embedding
6. 【20:11】RoPE：把位置信息放进 Q/K
7. 【30:18】因果注意力与多头拆分
8. 【38:22】SwiGLU：带门控的前馈网络
9. 【42:23】Pre-Norm、RMSNorm 与 GPT Block
10. 【46:24】拼装 Decoder 与输出投影
11. 【50:28】训练、验证与早停
12. 【58:32】提示与逐步采样生成

---

## 1. GPT Block：Decoder-only 主干

GPT Block 接收 prompt 或已生成前缀的表示，经 Masked Self-Attention、残差与归一化、前馈子层，再重复堆叠。最终隐藏状态投影到词表得到 logits，按解码策略选择 token 并追加到前缀。Decoder-only GPT 不含 Encoder，也不含 Encoder–Decoder Cross-Attention。

![图｜原视频截图 @00:00](attachments/34_0000.jpg)
*图1：GPT Block：Decoder-only 主干，原视频 @00:00*

![图｜原视频截图 @00:09](attachments/34_0009.jpg)
*图2：GPT Block：Decoder-only 主干，原视频 @00:09*

## 2. 本集讨论的现代化改动

示例将经典 Transformer 结构改成一套现代 GPT 风格配置：RoPE、Pre-Norm、RMSNorm、门控 FFN、部分线性层不带 bias，以及输入输出 Embedding 权重共享。它们是可选设计，不是所有现代模型必备的统一配方。

![图｜原视频截图 @02:08](attachments/34_0208.jpg)
*图3：本集讨论的现代化改动，原视频 @02:08*

## 3. 训练目标：让前缀预测下一个字符

教学目标是用五言诗格式训练字符级自回归模型。将完整序列右移构造输入与标签；训练时用真实前缀（Teacher Forcing），因果掩码屏蔽未来字符。推理时从 BOS 或提示字符开始逐步采样。小样本主要用于验证流程，不足以证明诗歌质量或泛化能力。


视频用古诗续写作例子：训练时输入诗句前缀，让每个位置预测紧接着的下一个字；生成时从 BOS 和提示字开始，一次生成一个字符，再把新字符接回前缀继续预测。训练数据采用 Teacher Forcing，模型每一步都看到真实前缀，推理时才使用自己的输出。

![图｜原视频截图 @04:59](attachments/34_0459.jpg)
*图4：训练目标：让前缀预测下一个字符，原视频 @04:59*

![图｜原视频截图 @05:44](attachments/34_0544.jpg)
*图5：训练目标：让前缀预测下一个字符，原视频 @05:44*

![图｜原视频截图 @08:01](attachments/34_0801.jpg)
*图6：训练目标：让前缀预测下一个字符，原视频 @08:01*

![图｜原视频截图 @09:44](attachments/34_0944.jpg)
*图7：训练目标：让前缀预测下一个字符，原视频 @09:44*

![图｜原视频截图 @10:29](attachments/34_1029.jpg)
*图8：训练目标：让前缀预测下一个字符，原视频 @10:29*

## 4. 超参数、诗歌数据与词表

视频描述从古诗数据中筛选四句、每句五字的诗，并把低频字映射为 UNK，以控制小数据实验的词表。此举会丢失稀有字信息；数据清洗、去重、训练验证划分和来源许可仍需单独确认。示例字符级词表与面向开放文本的通用分词器不是一回事。

![图｜原视频截图 @12:15](attachments/34_1215.jpg)
*图9：超参数、诗歌数据与词表，原视频 @12:15*

![图｜原视频截图 @13:35](attachments/34_1335.jpg)
*图10：超参数、诗歌数据与词表，原视频 @13:35*

## 5. 特殊字符、Teacher Forcing 与 Embedding

BOS、EOS、UNK 是序列边界或未知字符标记。Token ID 只是查表索引；Embedding 才是训练得到的向量。训练输入与标签错开一位，使位置 $t$ 的隐藏状态预测位置 $t+1$。本例诗句格式固定，省略了变长批次需要的 Padding 处理。

![图｜原视频截图 @14:18](attachments/34_1418.jpg)
*图11：特殊字符、Teacher Forcing 与 Embedding，原视频 @14:18*

![图｜原视频截图 @15:51](attachments/34_1551.jpg)
*图12：特殊字符、Teacher Forcing 与 Embedding，原视频 @15:51*

![图｜原视频截图 @17:24](attachments/34_1724.jpg)
*图13：特殊字符、Teacher Forcing 与 Embedding，原视频 @17:24*

![图｜原视频截图 @19:17](attachments/34_1917.jpg)
*图14：特殊字符、Teacher Forcing 与 Embedding，原视频 @19:17*

## 6. RoPE：把位置信息放进 Q/K

RoPE 在注意力中对成对维度的 Q 与 K 施加位置相关旋转，让点积包含相对位置依赖；V 通常不旋转。它与经典 Transformer 将正弦位置向量加到输入上的方式不同。示例用频率基数生成旋转角度；可支持的上下文长度和外推效果仍依具体实现与训练设置。

![图｜原视频截图 @20:38](attachments/34_2038.jpg)
*图15：RoPE：把位置信息放进 Q/K，原视频 @20:38*

![图｜原视频截图 @21:50](attachments/34_2150.jpg)
*图16：RoPE：把位置信息放进 Q/K，原视频 @21:50*

![图｜原视频截图 @26:10](attachments/34_2610.jpg)
*图17：RoPE：把位置信息放进 Q/K，原视频 @26:10*

![图｜原视频截图 @27:54](attachments/34_2754.jpg)
*图18：RoPE：把位置信息放进 Q/K，原视频 @27:54*

![图｜原视频截图 @28:32](attachments/34_2832.jpg)
*图19：RoPE：把位置信息放进 Q/K，原视频 @28:32*

![图｜原视频截图 @29:44](attachments/34_2944.jpg)
*图20：RoPE：把位置信息放进 Q/K，原视频 @29:44*

## 7. 因果注意力与多头拆分

每个位置只能读取当前及更早 token。注意力分数经因果 mask 后 Softmax，再按权重汇总 V。多头把 $d_{model}$ 分到多个 head 并行计算，拼接后恢复宽度。图中的分数热图有助于看因果可见区域，但不能据此把注意力权重直接等同于完整的模型解释。

![图｜原视频截图 @31:29](attachments/34_3129.jpg)
*图21：因果注意力与多头拆分，原视频 @31:29*

![图｜原视频截图 @32:36](attachments/34_3236.jpg)
*图22：因果注意力与多头拆分，原视频 @32:36*

![图｜原视频截图 @34:10](attachments/34_3410.jpg)
*图23：因果注意力与多头拆分，原视频 @34:10*

![图｜原视频截图 @34:20](attachments/34_3420.jpg)
*图24：因果注意力与多头拆分，原视频 @34:20*

![图｜原视频截图 @35:01](attachments/34_3501.jpg)
*图25：因果注意力与多头拆分，原视频 @35:01*

![图｜原视频截图 @38:05](attachments/34_3805.jpg)
*图26：因果注意力与多头拆分，原视频 @38:05*

## 8. SwiGLU：带门控的前馈网络

视频所说的门控前馈实现应称为 SwiGLU（SwiGLU 属于 GLU 变体），不是 SELU。典型形式为 $\mathrm{ SwiGLU}(x)=(\mathrm{Swish}(xW)\odot xV)W_2$，具体投影和偏置约定依实现而异。它以两个分支的逐元素门控替代普通 FFN 中单一激活路径，常需调整中间宽度以控制参数量。

![图｜原视频截图 @38:49](attachments/34_3849.jpg)
*图27：SwiGLU：带门控的前馈网络，原视频 @38:49*

![图｜原视频截图 @39:17](attachments/34_3917.jpg)
*图28：SwiGLU：带门控的前馈网络，原视频 @39:17*

![图｜原视频截图 @40:58](attachments/34_4058.jpg)
*图29：SwiGLU：带门控的前馈网络，原视频 @40:58*

![图｜原视频截图 @42:07](attachments/34_4207.jpg)
*图30：SwiGLU：带门控的前馈网络，原视频 @42:07*

## 9. Pre-Norm、RMSNorm 与 GPT Block

Pre-Norm 在子层之前归一化，再与输入做残差相加。RMSNorm 按均方根缩放特征，不像 LayerNorm 那样减去均值；它不是“证明均值不重要”，而是另一种经实验采用的设计。注意力与 FFN 子层可使用不带 bias 的线性投影，但这取决于模型配方。

![图｜原视频截图 @43:41](attachments/34_4341.jpg)
*图31：Pre-Norm、RMSNorm 与 GPT Block，原视频 @43:41*

![图｜原视频截图 @45:14](attachments/34_4514.jpg)
*图32：Pre-Norm、RMSNorm 与 GPT Block，原视频 @45:14*

![图｜原视频截图 @46:05](attachments/34_4605.jpg)
*图33：Pre-Norm、RMSNorm 与 GPT Block，原视频 @46:05*

![图｜原视频截图 @46:54](attachments/34_4654.jpg)
*图34：Pre-Norm、RMSNorm 与 GPT Block，原视频 @46:54*

## 10. 拼装 Decoder 与输出投影

多个 GPT Block 堆叠后，最终隐藏状态投影到字符词表大小，形成 logits。输入与输出词表相同的字符级语言模型可以选择权重共享（weight tying），但共享与否是架构决策。logits 之后的 temperature、Top-k 等属于采样策略。

![图｜原视频截图 @47:49](attachments/34_4749.jpg)
*图35：拼装 Decoder 与输出投影，原视频 @47:49*

![图｜原视频截图 @48:40](attachments/34_4840.jpg)
*图36：拼装 Decoder 与输出投影，原视频 @48:40*

![图｜原视频截图 @49:54](attachments/34_4954.jpg)
*图37：拼装 Decoder 与输出投影，原视频 @49:54*

## 11. 训练、验证与早停

训练按批次使用右移输入和标签，使用 AdamW、Dropout、权重衰减、Label Smoothing，并根据验证损失保存最佳权重、执行 Early Stopping。视频报告的轮数与损失只是该次小语料实验的结果；训练集曲线下降不等于泛化提升，验证集划分也要防止诗句重复或近似泄漏。

![图｜原视频截图 @50:29](attachments/34_5029.jpg)
*图38：训练、验证与早停，原视频 @50:29*

![图｜原视频截图 @51:26](attachments/34_5126.jpg)
*图39：训练、验证与早停，原视频 @51:26*

![图｜原视频截图 @52:44](attachments/34_5244.jpg)
*图40：训练、验证与早停，原视频 @52:44*

![图｜原视频截图 @52:57](attachments/34_5257.jpg)
*图41：训练、验证与早停，原视频 @52:57*

![图｜原视频截图 @54:33](attachments/34_5433.jpg)
*图42：训练、验证与早停，原视频 @54:33*

![图｜原视频截图 @54:42](attachments/34_5442.jpg)
*图43：训练、验证与早停，原视频 @54:42*

![图｜原视频截图 @57:18](attachments/34_5718.jpg)
*图44：训练、验证与早停，原视频 @57:18*

## 12. 提示与逐步采样生成

推理时可从 BOS 加可选提示字符开始，每次将当前前缀送入模型取下一位置 logits，再应用重复惩罚、温度与 Top-k 采样，追加新字符直到 EOS 或长度上限。视频示例未使用 KV Cache，因此每一步都会重算前缀；小模型、短诗上便于讲解，不是高效推理写法。

示例模型学到固定诗体的部分格式，只能说明数据管线与 Decoder-only 训练流程能运行。诗意、押韵、平仄、事实可靠性与开放域泛化都没有因此得到验证。课程最后转向回顾学习路径与后续大模型训练知识。

![图｜原视频截图 @58:01](attachments/34_5801.jpg)
*图45：提示与逐步采样生成，原视频 @58:01*

![图｜原视频截图 @59:17](attachments/34_5917.jpg)
*图46：提示与逐步采样生成，原视频 @59:17*

![图｜原视频截图 @59:36](attachments/34_5936.jpg)
*图47：提示与逐步采样生成，原视频 @59:36*

---

## 经典 Transformer 与本例的变化

| 部分 | 经典 Transformer（原论文） | 本集 Mini GPT 示例 |
|---|---|---|
| 架构 | Encoder–Decoder | Decoder-only |
| 位置机制 | 输入端正弦位置编码 | 在 Q/K 上应用 RoPE |
| 归一化 | Post-LayerNorm | Pre-Norm + RMSNorm |
| 前馈网络 | ReLU FFN | SwiGLU 门控 FFN |
| 训练文本 | 翻译等序列到序列目标 | 字符级诗歌下一个 token 预测 |

这些是本例的实现选择；模型结构随配方变化。

## 补充阅读

- Su et al., [RoFormer: Enhanced Transformer with Rotary Position Embedding](https://arxiv.org/abs/2104.09864)
- Zhang & Sennrich, [Root Mean Square Layer Normalization](https://arxiv.org/abs/1910.07467)
- Shazeer, [GLU Variants Improve Transformer](https://arxiv.org/abs/2002.05202)
- Vaswani et al., [Attention Is All You Need](https://arxiv.org/abs/1706.03762)

## 名词速查

- **Decoder-only**：使用因果注意力逐 token 预测后续内容的 Transformer 架构。
- **GPT Block**：由注意力、前馈网络、残差和归一化组成的重复模块。
- **自回归**：按已有前缀逐步预测下一个 token。
- **RoPE**：将位置相关旋转作用于 Q/K 的位置编码方法。
- **Pre-Norm**：在注意力或 FFN 子层计算前先归一化输入的结构。
- **RMSNorm**：按均方根缩放特征的归一化方法，不减去均值。
- **SwiGLU**：使用门控线性单元和 SiLU 激活构成的前馈层变体。
- **因果掩码**：屏蔽未来位置，防止预测时偷看后文。
- **Teacher Forcing**：训练时用真实上一个 token，而不是模型采样结果作为输入。
- **Logits**：输出投影给出的未归一化 token 分数。
- **Temperature**：控制采样分布平坦程度的 logits 缩放参数。
- **权重绑定**：让输入 Embedding 与输出投影共享部分或全部参数。
- **早停**：验证指标不再改善时提前结束训练。
- **KV Cache**：保存历史 K/V 来避免自回归生成时重复计算。
- **UNK**：用于表示词表外内容的特殊 token；具体 tokenizer 可能不使用它。
