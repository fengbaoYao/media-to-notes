# 深度学习学习图

这组图按由浅入深的顺序串起 35 集课程。建议先看课程地图，再按编号阅读；遇到公式或实现细节时，回到对应集数的原笔记。

整体框架图以训练闭环为中心，四条方向内部按学习路径用箭头串联，并用虚线标出跨章节复用的概念。

1. [06｜整体框架图（组合式思维导图）](06-overall-framework-map.svg)：中心是训练闭环；方向内按流程前进，方向间显示 Embedding、Attention 和残差连接的关联。
2. [06｜整体框架图（分区结构版）](06-overall-framework-map-structured.svg)：同一内容的分区卡片排版，便于逐项对照。
3. [00｜35 集课程地图](00-course-roadmap.svg)：先建立全课程的路线感。
4. [01｜模型怎样学会预测](01-training-loop.svg)：理解前向、损失、反向传播和参数更新。
5. [02｜为什么图像任务常用 CNN](02-why-cnn.svg)：看图像结构如何影响网络连接方式。
6. [03｜从一个词，到理解上下文](03-from-word-to-context.svg)：串起词向量、RNN、Seq2Seq、Attention 与 Transformer。
7. [04｜Transformer 信息流](04-transformer-anatomy.svg)：分清 Encoder、Decoder 与三种注意力的 Q/K/V 来源。
8. [05｜GPT 下一个 Token](05-gpt-next-token.svg)：看清训练并行、生成逐步追加与采样位置。

## 对应笔记

- [课程目录（35 集完整入口）](<../00_课程目录.md>)
- **01–14 基础与训练**： [01 入门](<../01_如何入门深度学习——不要死磕 PyTorch 和数学_1440p.md>) · [09 MNIST 手写数字](<../09_识别手写数字——为什么你不该死磕 PyTorch 语法_1440p.md>) · [14 完整训练](<../14_如何训练一个深度学习模型_1440p.md>)
- **15–18 图像与 CNN**： [15 为什么用 CNN](<../15_为什么 CV 任务需要 CNN，MLP 怎么了_1440p.md>) · [16 卷积](<../16_CNN 核心：卷积层是如何提取图像特征的_1440p.md>) · [17 池化与分类](<../17_CNN 3 池化、分类与代码示例_1440p.md>) · [18 残差连接](<../18_残差连接： CNN 和 Transformer 的共同捷径_1440p.md>)
- **19–24 语言与序列**： [19 NLP 概述](<../19_NLP 概述：从规则穷举到 Transformer与大模型_1440p.md>) · [20 Embedding](<../20_Embedding 与word2vec：模型如何理解一个词_1440p.md>) · [21 RNN](<../21_RNN：模型开始理解自然语言序列_1440p.md>) · [22 LSTM / GRU](<../22_LSTM 与 GRU 如何改进 RNN 带来长期记忆_1440p.md>) · [23 Seq2Seq](<../23_编码器-解码器 与 Seq2Seq_1440p.md>) · [24 Attention](<../24_注意力机制：大模型前夜的最后一块拼图_1440p.md>)
- **25–34 Transformer 与 GPT**： [25 前置概念](<../25_Transformer 前置概念复习 Embedding、Attention、Softmax、FFN_1440p.md>) · [26 整体架构](<../26_Transformer 第一课：整体架构_1440p.md>) · [27 注意力](<../27_Transformer 注意力究竟在做什么_1440p.md>) · [28 多头注意力](<../28_Muti-Head Attention：多个角度提取特征_1440p.md>) · [29 位置编码](<../29_位置编码：让注意力理解Token 在序列中的位置_1440p.md>) · [30 维度](<../30_手搓Transformer前要知道的编码器工作流程 矩阵的维度究竟在怎么变化_1440p.md>) · [31 解码](<../31_Transformer解码器怎么预测出下一个Token？ Tempreture、Top-k、Top-_1440p.md>) · [32 Mini Transformer](<../32_一小时彻底掌握 Transformer 学完理论，手搓一个 Mini-Tranformer 实现英译_1440p.md>) · [33 GPT 路线](<../33_为什么是 Decoder-Only 的 GPT 赢了_2008p.md>) · [34 现代 GPT](<../34_一小时手搓现代 GPT 应用现代大语言模型工程优化，RoPE 旋转位置编码、PreNorm、RMSN_2008p.md>)
- **35 课程回顾**： [35 学习路径总结](<../35_深度学习课程内容串联与学习路径_2004p.md>)

## 阅读提示

图中用的是课程概念的简化示意，目的是看清数据流和概念关系。Transformer / GPT 的具体层顺序、归一化和位置编码实现会因模型而异；需要核对实现时，以对应笔记里的限定条件为准。
