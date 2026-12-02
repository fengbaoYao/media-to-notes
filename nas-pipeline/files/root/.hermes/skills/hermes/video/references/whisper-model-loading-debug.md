# Whisper 模型加载调试记录

## 问题

`WhisperModel()` 在 NAS 上调用时静默挂起：
- 进程状态：S+sleep
- VmRSS：4.5-5MB（远低于模型应有的 1.5GB）
- CPU：零（utime=0, stime=1）
- 无任何输出（即使有 print/flush）

## 根因

### 1. 缺少 `local_files_only=True`

`transcribe_nas.py` 调用：
```python
model = WhisperModel(MODEL_NAME, device="auto", compute_type="auto")
```

没有传 `local_files_only=True`。即便 `HF_HOME` 设对了，WhisperModel 也会尝试联网向 HuggingFace Hub 验证模型版本。NAS 网络不稳定时该验证会静默挂起（不是报错，是死等）。

**修复**（已应用）：
```python
model = WhisperModel(MODEL_NAME, device="auto", compute_type="auto", local_files_only=True)
```

### 2. HF_HOME 与默认缓存不一致

模型缓存在 `/root/.hermes/whisper-models/models/`，结构：
```
/root/.hermes/whisper-models/models/
├── hub/models--Systran--faster-whisper-medium/  (HuggingFace hub 缓存)
├── models--Systran--faster-whisper-medium/      (旧缓存，不与 HF_HOME 联动)
├── models--Systran--faster-whisper-large-v3/
└── CACHEDIR.TAG
```

默认缓存 `~/.cache/huggingface/hub/` 中没有 whisper 模型。设置 `HF_HOME=/root/.hermes/whisper-models/models` 后 huggingface_hub 会搜索 `models/hub/` 子目录——该目录确实有模型副本。

**回退方案**（脚本未修改 `local_files_only` 时）：
```bash
# 在默认缓存中创建软链
mkdir -p ~/.cache/huggingface/hub/
ln -sf /root/.hermes/whisper-models/models/models--Systran--faster-whisper-medium \
       ~/.cache/huggingface/hub/models--Systran--faster-whisper-medium
```
然后在调用处也加上 `local_files_only=True`。模型加载时间：medium ~2.3s，small ~0.8s。

### 3. 后台进程 + 中文内联坑

`terminal` 工具的 `background=true` + Python `-c` 内联脚本有个隐蔽问题：若 `-c` 代码块中包含大量中文字符串（如含中文的文件路径赋值、长标题变量），进程启动后立即卡死（4.5MB RSS，sleeping，零 CPU）。

**原因猜测**：shell 在解析长 `-c` 参数时对多字节字符的处理有问题，或 Hermes 后台进程管理的 pipe 存在编码截断。

**规避方案**：
- 用 `background=true` 执行 `.py` 文件而非 `-c` 内联
- 先 `write_file` 创建临时脚本到 `/tmp/`，再 background 执行
- 前台直跑也可（但会阻塞当前对话）

## 验证结果

| 测试 | 结果 | 耗时 |
|------|------|------|
| `WhisperModel('medium', local_files_only=True)` | ✅ 成功 | 2.3s |
| `WhisperModel('small', local_files_only=True)` | ✅ 成功 | 0.8s |
| 无 `local_files_only` + 默认缓存有软链 | ✅ 成功 | 2.3s |
| 无 `local_files_only` + 默认缓存无模型 | ❌ 挂起 | 60s+ |

## 诊断工具

```bash
# 1. 检查模型缓存
ls /root/.hermes/whisper-models/models/models--Systran--faster-whisper-medium/

# 2. 测试 CTranslate2 直接加载
python3 -c "
import ctranslate2
m = ctranslate2.models.Whisper(
    '/root/.hermes/whisper-models/models/models--Systran--faster-whisper-medium/snapshots/08e178d48790749d25932bbc082711ddcfdfbc4f',
    device='cpu', compute_type='int8')
print('OK')
"

# 3. 检查 HF_HOME 是否生效
python3 -c "
from huggingface_hub import snapshot_download
path = snapshot_download('Systran/faster-whisper-medium',
    cache_dir='/root/.hermes/whisper-models/models',
    local_files_only=True)
print('Snapshot:', path)
"

# 4. 检查进程状态
cat /proc/<PID>/status | grep -E 'State|VmRSS'
cat /proc/<PID>/stat | awk '{print \"state:\", $3, \"utime:\", $14, \"stime:\", $15}'
```
