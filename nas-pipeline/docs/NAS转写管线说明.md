# NAS 转写管线说明（视频 / 音频 → 文字）

> 记录时间：2026-12-01 ｜ 机器：UGREEN UGOS NAS（Debian 12 bookworm，内核 6.18.15）
> 所有数字均为本机实测，不是估算。

---

## 0. 一句话概括

**没有任何云端 ASR、没有 GPU、没有 torch。** 全流程在 NAS 的 CPU 上跑
`faster-whisper`（CTranslate2 推理引擎 + Systran 转换的 Whisper 权重，int8 量化），
上游是「拿音视频文件」的下载器（抖音/CDP、小宇宙/汽水音乐走 curl），
下游是「纠错 / 补标点 / 写笔记」的 DeepSeek V4-Flash（纯文本后处理，不碰音频）。

```
链接/文件 → 下载器 → 本地 mp4/m4a → transcribe_nas.py(faster-whisper) → _转写.json
                                                                    → _台词.md
                                                                    → _AI提示词.md
                                    ↓ (可选，LLM)
              correct_transcripts.py(纠错) → notes_from_transcripts.py(可读版)
                                          → notes_model_version.py(配图版)
                                    ↓
                        vault/Ai和我的学习笔记/视频/ → sync-notes.sh → 七牛 Kodo
```

---

## 1. 硬件与系统底座

| 项 | 实测值 |
|---|---|
| CPU | Intel Pentium Gold 8505（1P+4E，5 核 6 线程，最高 4.4 GHz） |
| 指令集 | AVX / AVX2 / FMA / F16C，**无 AVX-512** |
| 内存 | 15 GB（当前常驻占用 5 GB） |
| 系统盘 / | 107 GB（用 25 GB） |
| 数据盘 /home | 3.7 TB（用 2.3 TB） |
| Python | `/usr/bin/python3.11`（3.11.2，**不用 venv**） |
| ffmpeg | 7.1.1-Jellyfin（`/usr/bin/ffmpeg`） |

**为什么不用 venv**：NAS 上 venv 里的 PyAV/ffmpeg 动态库不全（`libavformat` 缺失），
所以转写一律用系统 Python 3.11；依赖装在 `/usr/local/lib/python3.11/dist-packages`（PEP 668 环境，pip 23.0.1）。

**为什么调用时写裸 `python3.11` 而不是 `/usr/bin/python3.11`**：
Hermes 的 lifecycle guard 会把带路径的可执行文件当成「被引用的脚本」去读，
读到二进制后解码出 NUL 字节 → `ValueError: embedded null byte`，命令直接失败。
裸命令不带斜杠就不触发这条路径。

## 2. 依赖（版本为实测）

| 包 | 版本 | 作用 |
|---|---|---|
| faster-whisper | 1.2.1 | Whisper 推理封装（分段、VAD、时间戳） |
| ctranslate2 | 4.7.1 | 真正的推理后端（int8 GEMM，CPU AVX2） |
| tokenizers | 0.23.1 | Whisper 分词 |
| onnxruntime | 1.25.1 | 跑 Silero VAD（`faster_whisper/assets/silero_vad_v6.onnx`） |
| av (PyAV) | 17.0.1 | 直接解 mp4/m4a 音频流，**不需要先转 wav** |
| numpy | 1.24.2 | 音频数组 |
| httpx | 0.23.3 | 下载器 HTTP |
| playwright | 1.59.0 | 抖音 CDP 拦截取直链（仅下载用） |

**没有装**：torch（不需要，CTranslate2 自带推理）、opencc、whisper.cpp。

## 3. 模型资产

目录：`/root/.hermes/whisper-models/models`（`HF_HOME` 指这里，**必须** `local_files_only=True`，
否则 WhisperModel 会联网校验版本，NAS 网络差时静默挂起——症状是进程 sleep、RSS < 5 MB、0% CPU）。

| 模型 | 体积 | 用途 |
|---|---|---|
| `models--Systran--faster-whisper-large-v3` | 2.9 GB | **默认**：中文/英文/混合、歌曲、播客 |
| `models--Systran--faster-whisper-medium` | 1.5 GB | 纯中文短视频，速度优先 |
| `models--Systran--faster-distil-whisper-large-v3` | 24 KB（空壳） | 没下全，不可用 |
| **合计** | **8.7 GB** | 其中 `models/hub/` 下 4.4 GB 是**完全重复**的旧副本 |

单个模型内容：`model.bin`（int8 权重，large-v3 约 3.09 GB 原尺寸）+ `tokenizer.json` +
`vocabulary.json` + `config.json` + `preprocessor_config.json`。
`model.bin` 在 snapshots 里是软链，真正数据在 `blobs/`（HF cache 布局）。

## 4. 脚本分层（谁干什么）

### 4.1 唯一真正的转写引擎：`transcribe_nas.py`
`/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py`（152 行）

- 用法：`transcribe_nas.py <音视频路径> [输出目录]`，**全部配置走环境变量**（没有 argparse）
- 环境变量：`HF_HOME`、`WHISPER_MODEL`（默认 medium）、`WHISPER_LANGUAGE`（默认 zh，空串=自动检测）、
  `WHISPER_BEAM`（默认 5）、`WHISPER_BEST_OF`、`WHISPER_COND_PREV`、`OMP_NUM_THREADS`（→ `cpu_threads`）
- 核心 5 行：
  ```python
  WhisperModel(model_size, device="cpu", compute_type="int8",
               local_files_only=True, download_root=hf_home, cpu_threads=threads)
  segments, info = model.transcribe(str(path), language=language,
                                    beam_size=beam, best_of=best_of,
                                    condition_on_previous_text=cond_prev,
                                    vad_filter=True)
  ```
- **输出目录取 `os.path.dirname(音视频)`**：不给第二个参数就落在音视频旁边
- 产物三个：
  - `{名}_转写.json` → `[{start, end, text}, ...]`（秒，float）
  - `{名}_台词.md` → 每段一行 `**[mm:ss]** 文本`
  - `{名}_AI提示词.md` → 给 LLM 的 prompt 模板 + 全篇带时间码文本
- `os.umask(0o022)` + 每个文件 `chmod 644`（后台进程默认 umask 077 → 产物 000，用户打不开）

### 4.2 统一入口：`video_pipeline.py`
`/root/.hermes/workflows/video_pipeline.py`

- 子流程：`--list-qualities` / `--select-quality` / `--no-transcribe` / `--transcribe-only` / 正常 = 下载+转写
- 下载走 `video_download.platforms.douyin.DouYinDownloader`（Playwright + CDP 拦截 `aweme/detail` 响应）
- 转写就是 `subprocess.run([PYTHON_BIN, transcribe_nas.py, video_path], timeout=18000, env=...)`，
  环境里塞 `HF_HOME` + `WHISPER_MODEL`（`--model` 默认 large-v3）+ `WHISPER_LANGUAGE`
- 跑完自动 `sync-notes.sh`

### 4.3 应急下载：`download_and_transcribe.py`
`/root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py`

抖音标题常带长描述 → 文件名超 255 字节 → `[Errno 36] File name too long`。
这个脚本走 Python API（`DouYinDownloader.get_video_info()`，**不需要 Chrome CDP**），
标题截 50 字 + `sanitize_filename`，输出目录用 `{video_id}_{画质标签}` 短名。
CLI：`--url / --quality（0=最高）/ --model / --lang`。

### 4.4 批量（合集/多集）
`/root/.hermes/skills/hermes/video/scripts/transcribe_batch.sh <视频目录> <输出根> [模型] [分片 k/n]`

- 按文件名排序处理（`NN_标题.mp4` = 课程顺序），已有 `_转写.json` 就 SKIP → **断点续跑**
- 每集独立子目录 + `_transcribe.log`，总进度 `_progress.log`（`START/DONE/FAIL + 耗时`）
- 第 4 个参数 `1/2`、`2/2` 可开两个进程各跑一半（吞吐约 +17%，见 §6）

### 4.5 长视频分片（X/Twitter 2 小时级）
`x_video_shard.py <video> <out.json> <idx> <start> <end> <threads>` +
`x_video_shard_run.sh`（3 片 × 2 线程，**间隔 75 秒交错启动**）+ `x_video_merge.py`（合并成标准三件套）

- 用 `clip_timestamps` 把视频切片交给模型；返回的时间戳是**绝对时间**，不要再加 offset
- 副作用：`clip_timestamps` 会让 `vad_filter` 失效

### 4.6 英文专用：`transcribe_en.py`
`/root/.hermes/scripts/transcribe_en.py`（skill 里也有一份副本）

- `large-v3` + `WHISPER_LANGUAGE=en` + **术语 `initial_prompt`**（PPO / GRPO / RLHF / Bradley-Terry / logits…）
- 每 60 秒打印进度与 ETA，输出 `_转写.json` / `_台词.md`，已有结果自动跳过
- 英文不加 initial_prompt 容易把专有名词音译成怪词

### 4.7 其它入口（同一引擎）
- **播客（小宇宙）**：`curl` 抓 `__NEXT_DATA__` 里 `enclosure.url` → `media.xyzcdn.net/...m4a` →
  同一个 `transcribe_nas.py`（`WHISPER_LANGUAGE=""` 自动检测）→ `make_plain_transcript.py` 出 90 秒窗口分段的原文
- **汽水音乐单曲**：短链 → `music.douyin.com/qishui/share/track?track_id=...` → SSR 里抓 `douyinvod` 的
  `mime_type=audio_mp4` 直链 → curl 下载 → 转写（**必须关 VAD**，见 §8）
- **抖音图文**：`douyin_download_images.py`（只下载，不转写）
- **合集/作者批量**：`douyin_collection.py` / `douyin_user_posts.py`（页面上下文 `byted_acrawler.frontierSign` 签名翻页）

## 5. 数据流与目录

| 阶段 | 路径 |
|---|---|
| 下载落地 | `/root/.hermes/downloads/`（用户在文件 App 里**看不到**） |
| 转写工作区 | `/home/your-user/笔记/视频转写工作区/{名}/`（2.3 GB，不参与同步） |
| 笔记 vault | `/home/your-user/笔记/Ai和我的学习笔记/视频/`（82 MB，会同步） |
| 声音/视频收藏 | `/home/your-user/抖音视频/`、`/home/your-user/音乐/` |
| 同步脚本 | `/usr/local/bin/sync-notes.sh`（3-way merge push）+ `/usr/local/bin/copy_note_to_vault.sh` |
| 远端 | `qiniu:nas-transcripts/Ai和我的学习笔记/`，`视频/*.md` 另走拍平推送，`/tmp/video_synced.txt` 防重推 |

注意：`video_pipeline.py` 调转写时**不传输出目录**，所以单条视频的 `_转写.json/_台词.md`
是落在 `/root/.hermes/downloads/`（音视频旁边），不是工作区；批量脚本才建工作区子目录。
用户说「找不到转写」时先查这两处。

## 6. 速度与并行（本机实测）

| 配置 | 吞吐 | 说明 |
|---|---|---|
| medium，`OMP_NUM_THREADS=4`，int8 | ≈ 1.0x 实时 | 14:25 → 15:45；6:12 → 6:00 |
| large-v3，beam=5，4 线程 | ≈ 0.5–0.7x | 今晚 139 s 歌曲 → 250 s |
| large-v3 + `beam=1 best_of=1 cond_prev=0` | **1.79x** | 单进程 4 线程（默认 beam5 只有 0.92x） |
| 2 路分片 × 各 2 线程 | **2.09x 合计** | 批量最优 |
| 3 路并行 × 各 2 线程（英文课） | 每路 0.60–0.62x | 折合 ≈1.8x 合计 |
| 112 分钟播客（large-v3 单路） | 177 分钟 | 1.05x，别按 1.6x 估死 |

- **CPU 是硬上限**：8505 只有 5 核 6 线程，加线程收益很快饱和；想快只能降 beam 或分片
- **内存**：单进程 RSS 稳定在 2–2.5 GB；3 片同时冷启动（模型加载）会吃满 15 GB 触发 swap
  → `x_video_shard_run.sh` 里各片间隔 75 秒启动
- 批量实测：深度学习合集 35 集 / 15.3 小时音频 ≈ 7.2 小时转完（2 路），纠错 6 分钟

## 7. 下游 LLM 后处理（可选，DeepSeek V4-Flash）

Key 在 `/root/.hermes/.env` 的 `DEEPSEEK_API_KEY`，base `https://api.deepseek.com`。
**`deepseek-v4-flash` 是思考型模型，必须传 `"thinking": {"type": "disabled"}`**，
否则 reasoning 吃光 `max_tokens` → `content=""` + `finish_reason=length`（脚本已默认关）。

| 脚本 | 输入 → 输出 | 关键参数 |
|---|---|---|
| `correct_transcripts.py` | `_转写.json` → `NN_标题.md` + `00_课程目录.md` | 2500 字 / 60 行分片，并发 3，只允许修同音字/术语/大小写/标点，禁增删；解析失败拆半重试 |
| `notes_from_transcripts.py` | 逐字稿 → 可读笔记（`## 内容概览` + 语义分段正文） | 全篇一次出概览 + 6000 字分块重写（非摘要） |
| `notes_model_version.py` | 逐字稿 + 抽帧 → 带图整理版 | 半开区间 `[a,b)` 切片；模型补充内容必须标 `> **扩展**` |
| `extract_slides.py` | 视频 → 关键帧 + 联系表 | 场景检测 `--scene`，静止段(plateau)检测 + 拉普拉斯清晰度门槛 |
| `x_notes_zh.py` / `podcast_notes_zh.py` | 转写 JSON → `_笔记.md` + `_笔记V2.md` | 三遍：overview → 分块重写 → 分块细节，断点续跑 `_v1_parts/` |

实测：35 集纠错 6 分钟（关思考后单片 168 s → 8 s）；35 集可读版 12 分钟出 40.9 万字；
99 分钟播客 4 分钟出两版笔记。

## 8. 已知坑（都是踩出来的，决定了上面的设计）

1. **VAD 会吃掉歌声**：`vad_filter=True` 是 `transcribe_nas.py` 里硬编码的。纯歌曲/音乐，
   Silero VAD 判成非人声 → 整首只出 1 段，内容还是幻觉句（实测输出「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」，
   18.6 s 就"跑完"）。**看到 1 段的"成功"要当失败**。歌曲要 `vad_filter=False` + `condition_on_previous_text=False` +
   `initial_prompt` 给首句歌词（例：`/root/.hermes/downloads/qishui/transcribe_song.py`）。
2. **medium + `language=zh` 遇英文 = 繁体乱码**；large-v3 即使强制 zh 也能正确输出英文。
3. **中文转写没有标点**：large-v3 + zh 全篇 `。！？` 计数为 0 → 必须按时间窗口/语义分段，
   或交给 LLM 补标点（只允许加标点，改字要白名单 + 逐字校验）。
4. **`transcribe_nas.py` 运行期零进度输出**：`Starting (...)` 之后可能 2 小时无日志。
   判断"在干活"看 `ps -o pid,etime,time,%cpu,rss -p <pid>`：CPU 时间持续涨 + %CPU 300%+。**别因日志静止就 kill**。
5. **文件名过长**：抖音标题含长描述 → `[Errno 36]`。用应急脚本（标题截 50 字）或 `sanitize_filename`。
6. **`background=true` 不继承环境变量**：`HF_HOME` / `OMP_NUM_THREADS` / `WHISPER_MODEL` 必须内联在命令里。
7. **跨文件系统移动用 `shutil.move`**，`os.rename` 报 `Errno 18`（/root 与 /home 是两个卷）。
8. **产物权限 000**：后台进程 umask → 用户打不开；脚本已加 `umask(0o022)` + `chmod 644`。
9. **`read_file` 会把纯中文长 md 误判成二进制**（文件本身是合法 UTF-8）→ 用 `python3` 读或 `file` 判定。
10. **抖音登录态 30 天过期**：过期表现是 CDP 报 `Could not capture aweme/detail API`，但 Python API 仍能下。

## 9. 长任务韧性（十几小时的任务怎么活着跑完）

- 一律 `terminal(background=true, notify_on_complete=true)`，前台 600 s 上限必然不够
- 把「转写 → 纠错 → 索引 → 同步」串成 `pipeline.sh` 后台跑，再挂 **30–60 分钟 cron 看门狗**
  （`no_agent=true` + 脚本，stdout 为空即静默）：进程死了 `setsid nohup` 自动重启，全部完成只通知一次
- 现成模板：`/root/.hermes/scripts/dl_watchdog.sh`、`/root/.hermes/scripts/xhs_transcribe_watchdog.sh`、
  `templates/watch_transcribe.sh`
- `cronjob(action='create', script=...)` 只接受 `~/.hermes/scripts/` 下的**相对文件名**，传绝对路径会被拒

## 10. 怎么用（速查）

```bash
# 1) 普通抖音链接：下载+转写一条龙（large-v3）
python3.11 /root/.hermes/workflows/video_pipeline.py "<完整URL>" --model large-v3

# 2) 应急（文件名长/CDP 挂）：Python API 直连
OMP_NUM_THREADS=4 python3.11 \
  /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py \
  --url "<完整URL>" --quality 0 --model large-v3 --lang zh

# 3) 已有文件只转写
WHISPER_MODEL=large-v3 WHISPER_LANGUAGE=zh OMP_NUM_THREADS=4 \
HF_HOME=/root/.hermes/whisper-models/models \
python3.11 /root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py \
  "<file.mp4>" "<out_dir>"

# 4) 一个目录批量（可断点续跑；1/2、2/2 开两路）
OMP_NUM_THREADS=4 bash /root/.hermes/skills/hermes/video/scripts/transcribe_batch.sh \
  "<视频目录>" "<输出根>" large-v3

# 5) 英文长视频（术语提示 + ETA）
WHISPER_LANGUAGE=en OMP_NUM_THREADS=2 python3.11 /root/.hermes/scripts/transcribe_en.py \
  "<video.mp4>" "<out_dir>" large-v3
```

## 11. 可优化项（现状记录，未动）

1. `models/hub/` 下 4.4 GB 与 `models/models--*` 完全重复（旧路径遗留），删掉不影响运行。
2. `correct_transcripts.py` 等默认 `--episodes` 指向 `/root/.hermes/tmp/dl_collection/episodes.json`，
   跑新批次必须显式传，否则索引/标题会串到旧合集。
3. 没有说话人分离（diarization），多人播客只能靠内容判断谁在说。
4. `transcribe_nas.py` 的输出目录是"音视频所在目录"，与 skill 文档里写的「工作区」不一致 —— 记忆里容易踩。
