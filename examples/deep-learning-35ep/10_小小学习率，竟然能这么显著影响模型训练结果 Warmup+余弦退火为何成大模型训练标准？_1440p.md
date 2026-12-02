# 10 小小学习率，竟然能这么显著影响模型训练结果

> 合集：深度学习（共 35 集）｜学习顺序：12/35｜原视频：10/35｜时长 24:15
> 来源：https://www.douyin.com/video/7645962823805308210
> 整理：按逐字稿时间顺序重整 + 配图（原视频截图 23 张）
> 说明：区分预先计划的调度器和验证指标驱动的调度器；性能比较只作为视频实验示例。

## 讲解导览
1. 【00:00】学习率为什么需要调度
2. 【02:02】训练节奏与 Warmup
3. 【04:03】Warmup 实验与边界
4. 【06:03】Step 与 MultiStep 衰减
5. 【08:04】ExponentialLR 指数衰减
6. 【10:05】CosineAnnealingLR 余弦退火
7. 【12:07】Cosine Warm Restarts
8. 【14:09】看懂曲线并谨慎比较
9. 【16:11】ReduceLROnPlateau
10. 【18:13】Warmup + Cosine 的使用场景
11. 【20:13】OneCycleLR：按 batch 更新
12. 【22:13】调度器对比实验
13. 【24:13】选择与总结


## 1. 学习率为什么需要调度

学习率 $\eta$ 控制一次参数更新的步幅。固定学习率可以训练模型；调度器（scheduler）则按照步数、epoch 或验证指标改变优化器的学习率。Adam、AdamW 等会根据每个参数的梯度历史做自适应缩放；这不等同于 scheduler，实际有效更新同时受到优化器和调度器影响。

学习率过大可能不稳定，过小可能训练缓慢。课程演示了同一个 MNIST MLP 在不同固定学习率下的差异，但具体结果受初始化、批量大小、优化器与训练时长影响，不能据此把 0.1 当作普遍合适的数值。

![原视频画面：学习率是训练中的敏感超参数之一。](attachments/10_0017.jpg)
*图1：scheduler 改变训练过程中优化器使用的学习率。*

## 2. 训练节奏与 Warmup

Warmup（预热）在训练早期把学习率从较低值逐步提高到目标值。常见线性形式为：

$$\eta_t=\eta_{start}+\frac{t}{T_w}(\eta_{max}-\eta_{start}),\qquad 0\le t<T_w$$

其中 $T_w$ 是预热步数。预热的长度可以按绝对优化步数设置，也可以按总训练步数比例指定。如何选择取决于数据量、全局 batch、优化器、模型和已验证过的配方；“总步数的 5%–10%”只能是某些设置的试验起点，不是规则。


视频先回到手写数字识别的两层 MLP，分别试学习率 10、1、0.1 和一个很小的值：0.1 的效果还可以，学习率为 1 时准确率不到 60%，过大或过小都不理想。随后再讲调度器：训练初期先用 Warmup 逐步升高学习率，后段配合 Cosine 慢慢降下来。学习率不只要选一个合适的数，也要安排好它随训练变化的节奏。

![原视频画面：训练开始、快速优化与后期精修的学习率节奏。](attachments/10_0255.jpg)
*图2：Warmup 只覆盖训练开始的一段时间，之后需要选择主调度曲线。*

![原视频画面：Warmup 线性上升公式与参数。](attachments/10_0423.jpg)
*图3：线性预热按步数逐渐将学习率升到峰值。*

## 3. Warmup 实验与边界

预热可以减少部分训练配置在起始阶段的不稳定，但它不是对所有模型都必需，也不能单独保证最终指标提高。视频演示的是较小 MLP 与特定学习率设定，差异较小；大型模型和不同训练配方的收益需要单独评估。

![原视频画面：固定学习率与加入预热后的训练曲线对比。](attachments/10_0624.jpg)
*图4：该实验中预热影响了早期曲线，但差异依赖具体模型与配置。*

![原视频画面：Warmup 对准确率的示例比较。](attachments/10_0641.jpg)
*图5：一次简单任务的结果不能证明某策略对所有任务更好。*

## 4. Step 与 MultiStep 衰减

`StepLR` 每隔固定数量的 epoch 把学习率乘以系数 $\gamma$；`MultiStepLR` 则在预先列出的 milestone 到达时衰减。PyTorch 中常见示例是在每个 epoch 训练后调用 `scheduler.step()`。

```python
scheduler = torch.optim.lr_scheduler.StepLR(
    optimizer, step_size=30, gamma=0.1
)
for epoch in range(epochs):
    train_one_epoch(...)
    validate(...)
    scheduler.step()
```

两者简单可控，但衰减节点需要预先设定。如果训练数据、总时长或收敛速度变化，旧节点可能不再合适。

![原视频画面：按固定间隔或指定里程碑降低学习率。](attachments/10_0817.jpg)
*图6：Step 与 MultiStep 都是预先规划节点的调度方式。*

## 5. ExponentialLR 指数衰减

`ExponentialLR` 每次调用都把当前学习率乘以 $\gamma$，连续 $t$ 步后约为 $\eta_t=\eta_0\gamma^t$。因为重复相乘，$\gamma$ 与总步数共同决定衰减幅度；看起来很小的系数差异也会在长训练里累积。

它不是“已经没人用”的方法，而是在某些任务中仍可作为简单调度选择。是否合适要看目标曲线与训练预算；固定指数衰减并不天然满足所有训练任务的早期和后期需求。

![原视频画面：指数衰减每一步都乘固定系数。](attachments/10_0832.jpg)
*图7：指数衰减曲线由初始学习率、gamma 和总步数共同决定。*

## 6. CosineAnnealingLR 余弦退火

余弦退火在一个设定周期内逐步降低学习率，常见形式为：

$$\eta_t=\eta_{min}+\frac{\eta_{max}-\eta_{min}}{2}\left(1+\cos\frac{\pi t}{T_{max}}\right)$$

其中 $T_{max}$ 决定调度周期长度，$\eta_{min}$ 是最低学习率。曲线从高处开始，下降速度随阶段变化。它常用于训练配方，但峰值、最低值和总步数仍需按任务确定。

![原视频画面：CosineAnnealingLR 公式与 PyTorch 调用。](attachments/10_1034.jpg)
*图8：余弦退火按预设周期降低学习率。*

## 7. Cosine Warm Restarts

Warm Restarts 周期性地在余弦退火后重新提高学习率，形成多次探索周期。PyTorch 的 `CosineAnnealingWarmRestarts` 可以设置首个周期长度 `T_0` 与后续周期倍数 `T_mult`。

重启有时能改变搜索轨迹，但不能保证跳出局部极小值或得到更好的泛化。在 PyTorch 中调度器提高学习率时，不等于自动清空 SGD 动量或 Adam 的一阶、二阶状态；若优化器状态与新学习率不匹配，训练效果要观察验证。重启也增加周期长度等配置，需要额外调试。

![原视频画面：余弦学习率退火重启周期示意。](attachments/10_1049.jpg)
*图9：每个新周期都会重新升高学习率，再开始一轮下降。*

![原视频画面：不同学习率曲线的对比。](attachments/10_1208.jpg)
*图10：不同曲线在每个训练阶段给优化器的步长不同。*

## 8. 看懂曲线并谨慎比较

比较调度器时，至少要同时看学习率曲线、训练损失、验证表现和优化步数。让两种方法用相同 epoch 数，未必等于相同的有效训练预算；某些 scheduler 是按 batch 更新，另一些按 epoch 更新。

课程图表展示了不同曲线的节奏，图中的优劣属于对应实验设置。小型 MNIST 任务并不能充分代表大规模图像或语言模型的训练。

## 9. ReduceLROnPlateau

`ReduceLROnPlateau` 监控验证指标：若一段时间内没有改善，就把学习率按比例降低。它不需要预先准确猜出衰减 epoch，但依赖有效的验证指标，且受 `patience`、阈值和最低学习率影响。

```python
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer, mode="min", factor=0.1, patience=5
)
for epoch in range(epochs):
    train_one_epoch(...)
    val_loss = validate(...)
    scheduler.step(val_loss)  # 在验证之后传入监控指标
```

它通常只会降低学习率，不会自动升回去；`patience` 又带来反应滞后。反复用测试集选学习率会造成测试集信息泄漏，应使用验证集调度或选型，把测试集留给最终评估。

![原视频画面：根据验证效果停滞触发学习率下降。](attachments/10_1450.jpg)
*图11：Plateau 调度根据监控指标判断是否降低学习率。*

![原视频画面：ReduceLROnPlateau 的 API 和调用位置。](attachments/10_1557.jpg)
*图12：此调度器在验证完成后调用 `step(metric)`。*

![原视频画面：按训练场景选择预设曲线或指标驱动调度。](attachments/10_1720.jpg)
*图13：是否知道训练总时长、验证成本和复现要求都会影响选择。*

## 10. Warmup + Cosine 的使用场景

先预热、再余弦下降的方案结合了初期逐步提高学习率与后期逐渐减小步长的做法。它是很多预训练配方中的常见选择，但“所有大模型都这样训练”或“无需调试”都说得过满：峰值学习率、预热长度、总步数、权重衰减等仍是关键设置。

当总训练步数已知、希望学习率可预测、昂贵训练中不便频繁验证时，预先规划的曲线比较方便。若训练时长未知且验证成本低，指标驱动调度也可能合适。

![原视频画面：Warmup 加 Cosine 的训练示例。](attachments/10_1821.jpg)
*图14：示例以线性预热接余弦下降，并与固定学习率比较。*

## 11. OneCycleLR：按 batch 更新

OneCycleLR 在一次完整训练周期中先提高学习率到峰值，再下降到很小的值。启用 `cycle_momentum` 时，动量通常与学习率反向变化。它要求知道总步数，或提供 `epochs` 和 `steps_per_epoch`；在每个训练 batch 完成优化器更新后调用 scheduler：

```python
scheduler = torch.optim.lr_scheduler.OneCycleLR(
    optimizer, max_lr=0.01,
    epochs=epochs, steps_per_epoch=len(train_loader)
)
for epoch in range(epochs):
    for batch in train_loader:
        optimizer.zero_grad()
        loss = ...
        loss.backward()
        optimizer.step()
        scheduler.step()
```

因此 OneCycleLR 的调用时机与按 epoch 调度的 StepLR 不同。总步数和数据加载器长度变化时要同步更新配置。大批量、SGD 与动量是某些实践中的常见搭配，但不是 OneCycleLR 的硬性适用条件。

![原视频画面：OneCycleLR 的学习率和动量设计。](attachments/10_1917.jpg)
*图15：OneCycleLR 先升后降，动量可在相反方向变化。*

![原视频画面：OneCycleLR 在 batch 循环内部调用 scheduler.step。](attachments/10_2102.jpg)
*图16：每完成一个训练 batch 后更新一次调度器。*

## 12. 调度器对比实验

视频比较固定学习率、Warmup + Cosine 和 OneCycleLR。在这个较小 MLP 上两种调度策略结果相近，并且都好于该实验中的固定学习率；这只说明特定设置下的观察。数据复杂度、模型结构、优化器、学习率峰值、正则化和训练预算改变后，排序可能反转。

![原视频画面：OneCycleLR 与 Warmup + Cosine 的结果对比。](attachments/10_2146.jpg)
*图17：曲线和准确率是当前小实验的观测，不是普遍排名。*

![原视频画面：展示小模型中 OneCycleLR 的曲线优势有限。](attachments/10_2220.jpg)
*图18：任务太简单时，调度器之间的指标差距可能很小。*

## 13. 选择与总结

- **训练时长已知且想要可复现曲线**：可试 Warmup + Cosine 或其他按步数预设的方案。
- **有稳定验证集且训练时长未知**：可试 ReduceLROnPlateau，并控制验证成本与调参次数。
- **希望在明确总步数内先升后降**：可试 OneCycleLR，确保它按 batch 调用且总步数正确。
- **周期性重新探索**：可试余弦重启，但应验证稳定性、收益和额外调参成本。

这些是试验方向，不是固定的任务到 scheduler 映射。记录实际学习率、每步数/epoch、优化器状态和验证指标，才能解释训练结果。

![原视频画面：学习率调度方法的总结与适用考虑。](attachments/10_2248.jpg)
*图19：用训练信息、验证能力和成本共同选择调度器。*

## 官方参考

- [PyTorch 学习率调度器概览](https://docs.pytorch.org/docs/stable/optim.html)
- [StepLR](https://docs.pytorch.org/docs/stable/generated/torch.optim.lr_scheduler.StepLR.html)
- [CosineAnnealingLR](https://docs.pytorch.org/docs/stable/generated/torch.optim.lr_scheduler.CosineAnnealingLR.html)
- [CosineAnnealingWarmRestarts](https://docs.pytorch.org/docs/stable/generated/torch.optim.lr_scheduler.CosineAnnealingWarmRestarts.html)
- [ReduceLROnPlateau](https://docs.pytorch.org/docs/stable/generated/torch.optim.lr_scheduler.ReduceLROnPlateau.html)
- [OneCycleLR](https://docs.pytorch.org/docs/stable/generated/torch.optim.lr_scheduler.OneCycleLR.html)

## 名词速查

- **学习率**：控制优化器每次更新尺度的超参数。
- **调度器**：按训练进度或验证指标调整学习率的规则。
- **Warmup**：训练早期从较低学习率逐步升到目标学习率。
- **StepLR/MultiStepLR**：按固定间隔或指定 milestone 衰减学习率。
- **ExponentialLR**：按固定倍数连续衰减学习率。
- **CosineAnnealingLR**：按余弦曲线逐步降低学习率。
- **Warm Restarts**：在周期性退火后重新提高学习率。
- **ReduceLROnPlateau**：监控验证指标停滞后降低学习率。
- **OneCycleLR**：一个训练周期内先提高再降低学习率的策略。
- **patience**：监控指标允许停滞的等待周期。
- **steps_per_epoch**：一个 epoch 中优化器更新的 batch 数。

## 补充原视频画面

![原视频画面：学习率调度补充截图。](attachments/10_0000.jpg)
*图20：对应讲解时段的补充截图。*

![原视频画面：学习率调度补充截图。](attachments/10_0208.jpg)
*图21：对应讲解时段的补充截图。*

![原视频画面：学习率调度补充截图。](attachments/10_0405.jpg)
*图22：对应讲解时段的补充截图。*

![原视频画面：学习率调度补充截图。](attachments/10_1250.jpg)
*图23：对应讲解时段的补充截图。*
