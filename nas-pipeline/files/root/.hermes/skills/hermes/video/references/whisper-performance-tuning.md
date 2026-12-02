# Whisper 性能调优

## 环境

- CPU: Intel Pentium Gold 8505 (1P + 4E, 6 threads)
- RAM: 16GB DDR4
- OS: UGOS NAS (Debian-based)
- Python: 3.11 (system, not venv)
- faster-whisper: latest (CTranslate2 4.7.1)
- Model: Systran/faster-whisper-medium (int8 量化后 ~500MB memory bandwidth)

## 关键优化参数

### OMP_NUM_THREADS=4

8505 是 1P+4E 混合架构。CTranslate2 用 OpenMP 做并行推理，4 线程刚好铺满 E-core，P-core 供 Python 主逻辑和系统调度。更多线程（如 6）反而因 E-core 争抢降低吞吐。

```bash
OMP_NUM_THREADS=4 /usr/bin/python3.11 transcribe.py ...
```

### compute_type=int8_float32

`compute_type='auto'` 默认行为：
- GPU: float16
- CPU: int8_float32

显式指定 `int8_float32` 等价于 auto 在 CPU 上的最优选择。权重用 int8 量化（1.5GB → ~500MB 等效内存带宽），部分计算用 float32 保持精度。实测 14min 视频可 1:1 实时。

### local_files_only=True

避免 WhisperModel 初始化时联网验证模型版本。NAS 网络不稳定时，不加此参数会静默挂死（VmRSS < 5MB, S+sleep, 零 CPU）。

```python
model = WhisperModel('medium', device='cpu', compute_type='int8',
                     local_files_only=True,
                     download_root='/root/.hermes/whisper-models/models')
```

### download_root

显式指定模型缓存路径。不用依赖 HF_HOME 环境变量（易被系统配置覆盖）。

### vad_filter=True

语音活动检测跳过视频中的静音段落。对话类视频通常有 10-20% 静音，可节省等量处理时间。对纯讲演内容特别有效。

## 实测基准（2026-05-13，8505 CPU, OMP_NUM_THREADS=4, medium, int8）

| 视频时长 | 转写耗时 | 倍率 | 片段数 |
|---------|---------|------|-------|
| 0:43 | 0:40 | **0.93x** | 20 |
| 6:12 | 6:00 | **0.97x** | 241 |
| 14:25 | 15:45 | **1.09x** | 488 |

结论：`medium` + 上述优化 ≈ 1:1 实时，远快于此前预期的 1:3。

## large-v3 预期

large-v3 模型 1.7GB（int8），参数量是 medium 的 ~2x。预计速度约 1.5-2x 实时。

## small 适用场景

- 长视频（>30min）：避免 1h timeout
- 精度要求不高：中文内容 small 精度足够
- 速度：medium 的 3-5x

## 排查卡死

进程卡死特征：`cat /proc/<pid>/status` 显示 VmRSS < 5MB, State S (sleeping), 零 CPU。

原因：
1. 未设 `local_files_only=True` → 联网验证挂死
2. HF_HOME 指向不存在路径 → 等 download 超时
3. 后台进程 + 中文内联代码 → shell 编码截断
