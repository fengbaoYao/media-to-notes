# 12 归一化：Transformer 用了都说好的训练技巧

> 合集：深度学习（共 35 集）｜学习顺序：11/35｜原视频：12/35｜时长 16:48
> 来源：https://www.douyin.com/video/7648618951622004004
> 整理：按逐字稿时间顺序重整 + 配图（原视频截图 14 张）
> 说明：区分原论文动机、各归一化方法实际计算的维度，以及训练与推理的行为。

## 讲解导览
1. 【00:00】初始化只管训练起点
2. 【02:00】标准化与归一化术语
3. 【04:03】表示尺度与 BN 基本形式
4. 【06:05】BatchNorm 训练和推理行为
5. 【08:06】BatchNorm 作用与边界
6. 【10:06】LayerNorm：每个样本独立归一化
7. 【12:08】Transformer 的 Add & Norm
8. 【14:09】GroupNorm、RMSNorm 与适用场景
9. 【16:09】总结：归一化是工具之一


## 1. 初始化只管训练起点

参数初始化决定网络在训练开始时各层的尺度。随着梯度更新，参数以及中间激活会继续变化。归一化层在网络内部重新计算某些维度上的统计量并重缩放表示，可帮助一部分模型更稳定或更容易优化；它不是对初始化的替代，也不能保证模型一定没有梯度消失、爆炸或过拟合。

![原视频画面：初始化只设定起点，参数训练中还会持续变化。](attachments/12_0009.jpg)
*图1：归一化关注训练过程中流经网络的中间表示。*

## 2. 标准化与归一化术语

统计学中，“标准化”通常指减去均值再除以标准差：

$$\hat{x}=\frac{x-\mu}{\sqrt{\sigma^2+\epsilon}}$$

Min-max 缩放则常把数值变到指定区间，例如 $[0,1]$。深度学习里，BatchNorm、LayerNorm 等层名沿用英文 normalization，实际通常是按某些维度计算统计量并标准化，再进行可学习的缩放和平移。不同语境使用“归一化”这个中文词时需看具体公式。

![原视频画面：Normalization 在深度学习语境中常指标准化式变换。](attachments/12_0207.jpg)
*图2：先按均值和标准差改变量纲，再让网络学习是否重新缩放。*

![原视频画面：一组数据减均值、除标准差后的分布。](attachments/12_0259.jpg)
*图3：标准化改变位置与尺度，不会把分布形状自动变成正态分布。*

## 3. 表示尺度与 BatchNorm 基本形式

BatchNorm 对指定特征计算批次统计量，再标准化并用可学习参数重新缩放、平移：

$$\mathrm{BN}(x)=\gamma\frac{x-\mu_B}{\sqrt{\sigma_B^2+\epsilon}}+\beta$$

其中 $\mu_B$、$\sigma_B^2$ 是该批次对应维度的均值和方差；$\epsilon$ 防止除数过小；$\gamma$、$\beta$ 是训练参数。先标准化再允许学习缩放和平移，避免把中间层输出永久限制为固定均值和方差。

![原视频画面：加入均值、方差、缩放和平移的归一化公式。](attachments/12_0419.jpg)
*图4：BatchNorm 标准化后还有可学习的缩放 γ 和偏移 β。*

![原视频画面：尺度改变不必然改变网络可学习的整体函数关系。](attachments/12_0432.jpg)
*图5：中间表示尺度可变，后续层也会参与学习其组合变换。*

## 4. BatchNorm 训练和推理行为

对于二维 MLP 输入 `[N,C]`，`BatchNorm1d(C)` 通常对 batch 维 $N$ 计算每个特征通道的统计量。对 CNN 输入 `[N,C,H,W]`，BatchNorm2d 对每个通道跨 batch 和空间维度计算统计量。

训练时使用当前 mini-batch 统计量，并更新运行均值和运行方差。推理时通常切到 `eval()`，使用训练期间记录的运行统计量；因此推理阶段可以一次处理单个样本。若 batch 特别小，训练统计可能噪声较大；数据很少或分布与训练差异较大时，运行统计也可能不合适。

视频把 BN 插在线性层之后、激活之前作为示范之一。实际放置顺序取决于架构设计，不是所有模型都必须以同一个顺序插层。


BatchNorm 在训练时会用当前小批次估计均值和方差，并保存运行统计量；推理时通常改用保存的统计量，所以同一张图片不会因旁边凑了哪些样本而改变归一化结果。LayerNorm 则对每个样本自己的特征做归一化，不依赖 batch；这也是它更适合变长文本和 Transformer 的原因之一。

![原视频画面：PyTorch 中在层之间使用 BatchNorm1d。](attachments/12_0649.jpg)
*图6：MLP 的 BatchNorm1d 需要与线性层输出维度匹配。*

![原视频画面：加入 BN 后激活标准差变化的对照。](attachments/12_0729.jpg)
*图7：此实验显示该网络设置下 BN 让激活尺度更稳定。*

## 5. BatchNorm 作用与边界

BN 原论文把层输入分布随参数变化称为“内部协变量偏移”，并以此说明设计动机；后续研究对这种解释提出了质疑。学习笔记更稳妥的表述是：BN 使用批次统计量重参数化中间激活，在不少网络中能改善优化和训练表现，但它的效果并不等于简单“消除内部协变量偏移”，也不是所有架构都需要 BN。

BN 不能保证每一层的梯度都处在理想范围，更不能单独保证测试集表现。数据增强、优化器、架构、学习率和批次大小都会参与结果。

![原视频画面：不同层激活尺度在训练中的比较。](attachments/12_0818.jpg)
*图8：归一化可稳定指定位置的统计量，但并非所有训练变量都会固定不变。*

## 6. LayerNorm：每个样本独立归一化

LayerNorm 对单个样本指定的特征维计算统计量，不依赖其他样本组成的 batch。对于 Transformer 常见的张量形状 `[B,T,D]`，若 `normalized_shape=D`，则会对每个样本、每个 token 的最后 $D$ 个特征分别计算均值和方差；它不会把不同 token 的向量混在一起求一个共同统计量。

这使 LayerNorm 不需要维护 BN 那类运行均值和方差，也适合 batch 大小变化的训练。对变长序列，实际实现仍须正确处理 padding 和 mask，不能仅凭“不依赖 batch size”就认定长度处理问题自动解决。

![原视频画面：对比 BN 与 LN 各自统计量的计算维度。](attachments/12_0848.jpg)
*图9：理解归一化层时，先确认它在哪些轴上计算统计量。*

![原视频画面：LayerNorm 在 PyTorch 网络中的用法。](attachments/12_1117.jpg)
*图10：`nn.LayerNorm(D)` 对每个位置最后的 D 维特征做归一化。*

## 7. Transformer 的 Add & Norm

Transformer 图中的 Add 通常表示残差相加，Norm 表示归一化；它们是不同操作。常见 PostNorm 形式先做子层，再把结果与输入相加后归一化；PreNorm 形式则可能先归一化再进入子层，最后做残差相加。具体模型必须看其真实结构，不能只依据图上“Add & Norm”四个字假定顺序。

![原视频画面：Transformer 子层周围的残差相加与归一化。](attachments/12_1215.jpg)
*图11：Add 是残差相加，Norm 是归一化，次序随架构而异。*

![原视频画面：Transformer 编码器与解码器结构中的归一化位置。](attachments/12_1254.jpg)
*图12：网络图要结合实际采用的 PreNorm 或 PostNorm 结构阅读。*

## 8. GroupNorm、RMSNorm 与适用场景

**GroupNorm** 对每个样本独立地把通道划分为组，并在每组相关通道及空间位置上计算统计量；它不依赖 batch 维统计，因此常作为小 batch 视觉任务的选择。

**RMSNorm** 按特征向量的均方根缩放，不减去均值，通常保留可学习缩放参数。它的计算更简单，已用于部分 Transformer/语言模型架构；是否采用取决于具体模型与实验，不能概括成所有大语言模型都用 RMSNorm 或它总比 LayerNorm 好。

![原视频画面：课程总结 BN、LN、GN 与 RMSNorm 的对比。](attachments/12_1430.jpg)
*图13：方法间主要差异是统计维度、是否使用 batch 统计和是否中心化。*

## 9. 总结：归一化是工具之一

记住每种方法“对谁求均值和方差”比死记适用场景表更可靠：

| 方法 | 统计范围 | 常见使用考虑 |
|---|---|---|
| BatchNorm | 跨样本；卷积时每通道还跨空间位置 | 视觉网络常见；小 batch 统计不稳时需谨慎 |
| LayerNorm | 单个样本指定特征维；序列模型常按每个 token 的特征向量 | 不依赖 batch 统计，常用于 Transformer |
| GroupNorm | 单样本内按通道组与空间位置计算 | 小 batch CNN 的候选方案 |
| RMSNorm | 单样本特征向量的均方根 | 某些语言模型采用，是否合适需看架构 |

初始化决定训练起点，归一化处理网络中的中间尺度；激活、残差结构、优化器和学习率也共同影响训练。训练准确率高不等于测试泛化好，下一集将讲正则化。

## 参考资料

- Ioffe 与 Szegedy，2015：[Batch Normalization](https://arxiv.org/abs/1502.03167)。
- Ba、Kiros 与 Hinton，2016：[Layer Normalization](https://arxiv.org/abs/1607.06450)。
- Wu 与 He，2018：[Group Normalization](https://arxiv.org/abs/1803.08494)。
- Zhang 与 Sennrich，2019：[Root Mean Square Layer Normalization](https://arxiv.org/abs/1910.07467)。
- PyTorch 官方文档：[BatchNorm1d](https://docs.pytorch.org/docs/stable/generated/torch.nn.BatchNorm1d.html)、[LayerNorm](https://docs.pytorch.org/docs/stable/generated/torch.nn.LayerNorm.html)、[GroupNorm](https://docs.pytorch.org/docs/stable/generated/torch.nn.GroupNorm.html)。

## 名词速查

- **标准化**：减均值并除标准差，使一组值按所选统计量居中并缩放。
- **BatchNorm**：使用 batch 统计量进行标准化的层，推理时一般使用运行统计量。
- **LayerNorm**：按单样本指定特征维计算统计量的归一化层。
- **GroupNorm**：按单样本通道分组计算统计量的归一化层。
- **RMSNorm**：按均方根缩放、通常不减均值的归一化方式。
- **running statistics**：BatchNorm 在训练期间维护、推理时常用的均值和方差。
- **γ、β**：归一化后的可学习缩放和偏置参数。
- **ε**：加到方差或均方根中的小常数，帮助数值稳定。
- **PreNorm/PostNorm**：归一化在 Transformer 子层前或残差后等不同位置的结构变体。

## 补充原视频画面

![原视频画面：归一化讲解补充画面。](attachments/12_0000.jpg)
*图14：对应讲解时段的补充截图。*
