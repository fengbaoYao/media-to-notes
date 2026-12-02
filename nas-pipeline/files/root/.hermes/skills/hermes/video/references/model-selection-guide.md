# 转写模型选择指南

## 核心发现（2026-05-13）

### medium + language='zh' 对英文内容会输出乱码

**现象**：一个43秒的英文视频（Claude MCP服务器教程），用 `WhisperModel('medium', ...)` + `transcribe(language='zh')` 时，输出为繁体中文乱码：

```
如果你使用Claude Code, 這些是你需要的五個MCP伺服器。
首先是Purplexity MCP, 讓Claude在現實中搜索整個網絡...
```

原因：medium 模型强制用中文解码英文音频，产生大量误识。

**对比**：同样用 `large-v3` + `language='zh'`，输出完美英文：

```
If you use Claude code, these are the five MCP servers that you actually need.
First is Perplexity MCP, that lets Claude search the entire internet in real time...
```

large-v3 即使强制设为 `language='zh'`，仍能正确识别英文并输出。

### 实测性能对比

| 维度 | medium (int8_float32) | large-v3 (int8_float32) |
|------|----------------------|------------------------|
| 模型大小 | 1.5 GB | 1.7 GB |
| 模型加载 | 2.1-2.3s | 7.3s |
| 43秒视频 | 39.6s (0.93x) | 51.9s (1.2x) |
| 6分视频 | 6:00 (0.97x) | 估 ~10min (1.6x) |
| 14分视频 | 15:45 (1.09x) | 估 ~25min (1.7x) |
| 中文精度 | ✅ 优秀（几乎零错字） | ✅ 优秀 |
| 英文/混合精度 | ❌ 强制转繁体乱码 | ✅ 完美 |
| 语言自动检测 | 弱（强制跟随 language 参数） | 强（强制 zh 仍可输出英文） |

### 推荐策略

| 内容语言 | 推荐模型 | language 参数 | 原因 |
|---------|---------|-------------|------|
| 纯中文 | **medium** | `zh` | 够用，快，无质量损失 |
| 英文 | **large-v3** | 空（auto） | medium 会歪曲成中文 |
| 英中混合 | **large-v3** | `zh` 或空 | large-v3 能正确处理混合内容 |
| 不确定 | **large-v3** | 空（auto） | 自动检测，不依赖人工判断 |

### 注意事项

- `language='zh'` 的作用是 hint（提示），不是 strict（强制）。但 medium 会严格遵循它。
- `vad_filter=True` 对两种模型都有显著加速效果（跳过静音段）
- `beam_size=5` 对两种模型都是合理平衡值
- `compute_type='int8_float32'` 对两种模型都是 CPU 最优选择
