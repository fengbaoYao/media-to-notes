# NAS 音视频转写系统 · 说明文档

> 版本 1.0 ｜ 2026-12-01 ｜ 运行机器：绿联 UGOS NAS（Debian 12 bookworm，Intel Pentium Gold 8505，15 GB RAM）
> 姊妹文档：`NAS转写管线说明.md`（更偏代码/参数细节）；本文偏「能做什么、怎么搭起来的、坑在哪」。

---

## 一、这套系统能做什么

一句话：**给一个链接或一个文件，还你一份带时间码的逐字稿，以及（可选）可读笔记、带图整理版，并自动入 Obsidian vault 推到七牛云。**

### 1.1 支持的内容来源

| 场景 | 输入 | 处理链 | 参考耗时 |
|---|---|---|---|
| 抖音单条视频 | `v.douyin.com/xxx` 或 `www.douyin.com/video/<id>` | CDP 拦截取直链 → 下载 → 转写 → 笔记 | 10 分钟视频 ≈ 10–15 分钟 |
| 抖音合集 / 作者全部作品 | 任意一集的链接 | 签名接口翻页拿全集 → 批量下载 → 批量转写 | 35 集 / 15.3 h ≈ 7.2 h |
| 抖音图文帖 | `douyin.com/note/<id>` | 换成 `/video/<id>` 触发接口 → 逐张下无水印原图 | 秒级 |
| 汽水音乐单曲 | `qishui.douyin.com/s/xxx` | 解析 track 页 → 抓 SSR 里的 `audio_mp4` 直链 → 转写 | 2 分钟歌 ≈ 4 分钟 |
| 小宇宙播客 | `xiaoyuzhoufm.com/episode/<id>` | 抓 `enclosure.url` → 下 m4a → 转写 → 原文全文 | 100 分钟音频 ≈ 3 h |
| X / Twitter 长视频 | `x.com/<user>/status/<id>` | syndication API 取直链 → 下载 → 3 片并行转写 → 合并 | 2 h 视频 ≈ 67 分钟（3 片） |
| 已有本地文件 | mp4 / mkv / mov / m4a / mp3 | 直接转写（断点续跑） | 按 §2.6 速率 |

### 1.2 支持的产出物

| 产物 | 说明 | 由谁生成 |
|---|---|---|
| `_转写.json` | 结构化片段 `[{start, end, text}]`，秒级浮点时间戳 | `transcribe_nas.py` |
| `_台词.md` | 每段一行 `**[mm:ss]** 文本`（原始切片，无标点） | `transcribe_nas.py` |
| `_AI提示词.md` | 全篇带时间码文本 + 整理用的 prompt 模板 | `transcribe_nas.py` |
| `{集号}_标题.md` | **逐字稿版**：LLM 修正同音字/术语后，每 ~2 分钟一段 | `correct_transcripts.py` |
| `_笔记.md` | **可读笔记版**：补标点、语义分段、`###` 小标题，保留全部信息（非摘要） | `notes_from_transcripts.py` |
| `_笔记V2.md` | **三段式**：纯净精炼版 / 细节实录 / 核心思想总结 | `x_notes_zh.py`、`podcast_notes_zh.py` |
| 带图整理版 | 按原讲解顺序分节，每节配视频截图，扩展内容标 `> **扩展**` | `extract_slides.py` + `notes_model_version.py` |
| `_原文全文.md` | 90 秒窗口分段的纯原文（播客交付口径） | `make_plain_transcript.py` |
| vault 副本 + 云端副本 | `Ai和我的学习笔记/视频/*.md` → 七牛 `nas-transcripts` | `copy_note_to_vault.sh` + `sync-notes.sh` |

### 1.3 明确不支持

- **没有说话人分离（diarization）**：多人播客只能靠内容判断谁在说
- **没有 GPU / 没有云端 ASR**：全部 CPU 本地推理，不能实时流式
- **不能直接吃视频号 / B 站 / YouTube**（有 yt-dlp 就另说，现管线未接）
- 音乐/歌曲的"转写"质量取决于有无官方歌词（有就用官方，Whisper 只做时间参考）

---

## 二、怎么实现的

### 2.1 总体架构（四层）

```
┌─ 取数层 ────────────────────────────────────────────────┐
│ 抖音：Playwright + CDP 拦截 aweme/detail 响应            │
│ 备用：DouYinDownloader Python API（无 CDP）              │
│ 汽水/播客/X：curl 抓 SSR / API JSON 里的直链             │
└──────────────────────────┬──────────────────────────────┘
                           ↓ 本地 mp4 / m4a
┌─ ASR 层（核心，唯一引擎）───────────────────────────────┐
│ transcribe_nas.py                                        │
│   faster-whisper 1.2.1 → CTranslate2 4.7.1（int8, CPU） │
│   Silero VAD (onnxruntime) 做人声切分                    │
│   PyAV 直接解容器，不需要 ffmpeg 预转码                   │
└──────────────────────────┬──────────────────────────────┘
                           ↓ _转写.json / _台词.md
┌─ 后处理层（纯文本，DeepSeek V4-Flash）──────────────────┐
│ 纠错 → 逐字稿版 ｜ 重写 → 可读版 ｜ 抽帧+重写 → 带图版   │
│ 严格约束：只许改同音字/术语/标点，禁增删、禁总结          │
└──────────────────────────┬──────────────────────────────┘
                           ↓ Markdown
┌─ 分发层 ────────────────────────────────────────────────┐
│ vault/视频/ → sync-notes.sh（3-way merge push）→ 七牛   │
└─────────────────────────────────────────────────────────┘
```

设计上的三条硬约束：

1. **ASR 与 LLM 彻底解耦**——音频永远不离开本机，LLM 只处理已经转成文字的内容。
   所以断网、API 涨价、模型下线都不影响"能不能拿到逐字稿"。
2. **每个阶段都能断点续跑**——产物存在即跳过（`_转写.json` 存在 → SKIP；`_v1_parts/` 存在 → 跳过该块）。
3. **一切走文件，不走内存队列**——进程被杀、机器重启，重跑同一条命令就接着干。

### 2.2 取数层：各平台怎么拿到文件

| 平台 | 手法 | 关键点 |
|---|---|---|
| 抖音 | Playwright 启动 Chromium，拦 `aweme/v1/web/aweme/detail` 的响应体，取 `video.bit_rate[*].play_addr` | 需要登录态 `douyin_state.json`；`wait_until="domcontentloaded"`（`load` 事件必超时） |
| 抖音（备用） | `DouYinDownloader.get_video_info(url)` 直接调 API | 不需要 CDP；`Errno 36` 长文件名问题用标题截断规避 |
| 抖音合集 | 页面上下文里 `window.byted_acrawler.frontierSign({url})` 签名，再 `fetch(series/aweme)` | 裸 fetch 会 `status_code=5`；合集页 DOM 只有 6 集，必须走接口翻页 |
| 汽水音乐 | 短链 → `music.douyin.com/qishui/share/track?track_id=` → SSR HTML 里 grep `douyinvod` | URL 带 `mime_type=audio_mp4`；`\u002F` 转义要还原；下载必须带 Referer |
| 小宇宙 | 抓 `__NEXT_DATA__` 里同时含 `enclosure` 和 `title` 的 dict | 免费节目无需登录；`media.xyzcdn.net` 直链 |
| X / Twitter | `cdn.syndication.twimg.com/tweet-result?id=<id>&token=a` | 需走本地代理 `127.0.0.1:7890`（境外 TLS 常被重置）；选 `video/mp4` 里 bit_rate 最高档，不要 m3u8 |

### 2.3 ASR 层：转写到底在跑什么

核心只有 5 行（`transcribe_nas.py`）：

```python
WhisperModel(model_size, device="cpu", compute_type="int8",
             local_files_only=True,
             download_root="/root/.hermes/whisper-models/models",
             cpu_threads=OMP_NUM_THREADS)
segments, info = model.transcribe(path, language="zh", beam_size=5, best_of=5,
                                  condition_on_previous_text=True, vad_filter=True)
```

- **引擎选型**：`faster-whisper` 是 `openai/whisper` 的 CTranslate2 重实现，
  权重用 Systran 转换过的 `model.bin`（int8 量化）。**不需要 torch**，CPU 上跑 AVX2 GEMM。
- **为什么 int8**：模型内存带宽占用从 1.5 GB 降到 ~500 MB，实测速度提升明显，中文质量几乎无损。
- **VAD**：Silero VAD（`faster_whisper/assets/silero_vad_v6.onnx`）先切掉静音段，
  减少无效推理 —— 但对**音乐/歌曲**是灾难（见踩坑 P1）。
- **解码**：默认 `beam_size=5`（质量优先）。批量场景可降到 `beam=1 + best_of=1 + cond_prev=0`，实测 0.92x → **1.79x 实时**。
- **语言**：默认 `zh`；英文/中英混合必须 `large-v3`；不确定时置空让 auto 检测。
- **时间戳**：直接来自 segment 的 `start/end`，无对齐后处理，所以精度取决于切片粒度（一般 1–10 秒）。

### 2.4 后处理层：LLM 只做"整理"，不做"创作"

| 脚本 | 干什么 | 防呆设计 |
|---|---|---|
| `correct_transcripts.py` | 修同音字、术语、英文大小写、标点，合并碎句 | 2500 字 / 60 行分片；prompt 明令禁止删减增补总结；听不清标 `[听不清]`；JSON 解析失败拆半重试，小到 6 行仍失败就保留原文 |
| `notes_from_transcripts.py` | 两遍：全篇出概览 → 6000 字分块重写（补标点+分段+小标题，保留全部信息） | 输出到**独立文件夹**，不动逐字稿与原转写 |
| `notes_model_version.py` | 按原讲解顺序分节，每节配 1–3 张截图 | 切片用**半开区间** `[a,b)` 防重复；模型自行补充的内容必须标 `> **扩展**` |
| `extract_slides.py` | 抽关键帧 + 联系表 | 静止段(plateau)检测而非场景切换点（切换点那帧常是糊的过渡画面）；拉普拉斯方差 ≥80、中央梯度像素占比 ≥0.02 双门槛 |
| `x_notes_zh.py` / `podcast_notes_zh.py` | 英文课/播客 → 两版笔记 | 断点续跑（`_overview.json` / `_v1_parts/` / `_v2_parts/`）；播客额外约束"不确定发言者就不许标人名""不许翻译口语风格" |

统一的 API 约定：`https://api.deepseek.com`，`DEEPSEEK_API_KEY` 从 `/root/.hermes/.env` 读，
模型 `deepseek-v4-flash`，**必须 `"thinking": {"type": "disabled"}`**（见踩坑 P3）。

### 2.5 分发层

```
工作区/{名}/*_笔记.md
   → copy_note_to_vault.sh 复制到 vault/Ai和我的学习笔记/视频/（用 H1 标题作文件名，chmod 644）
   → sync-notes.sh
        ① sync_files.py 3-way merge push 整个 vault
        ② 视频/*.md 再走"拍平推送"，/tmp/video_synced.txt 记账防重推
   → rclone → qiniu:nas-transcripts/Ai和我的学习笔记/视频/
```

注意 `视频/*.md` 的防重推是**按路径记账**：文件改过但已在追踪文件里，就不会重传，需要手动 `rclone copy` 补推。

### 2.6 性能与并行（全部为本机实测）

| 配置 | 吞吐 | 备注 |
|---|---|---|
| medium + 4 线程 + int8 | ≈ 1.0x 实时 | 14:25 视频 → 15:45 |
| large-v3 + beam5 + 4 线程 | 0.5–0.7x | 139 s 歌曲 → 250 s |
| large-v3 + beam1/best_of1/cond_prev0 | 1.79x | 质量略降，术语敏感内容别用 |
| 2 路分片 × 各 2 线程 | 2.09x（合计） | 批量最优档 |
| 3 路并行 × 各 2 线程 | 每路 0.60–0.62x | 英文课实测，10 小时音频约 3 小时墙钟 |

- **CPU 是硬上限**：5 核 6 线程，加线程很快饱和；提速只有降 beam / 分片两条路。
- **内存**：单进程 RSS 稳定 2–2.5 GB；3 片同时**冷启动**（加载模型）会吃满 15 GB 触发 swap，
  所以分片脚本各片间隔 75 秒交错启动。
- **零进度输出**：`transcribe_nas.py` 从 `Starting (...)` 到 `Done` 中间不打印任何东西，
  长音频 2 小时无日志是正常的。判断活着看 `ps -o pid,etime,time,%cpu,rss`（CPU 累计时间在涨 + %CPU 300%+）。

### 2.7 长任务怎么保证跑完

1. 一律 `background=true + notify_on_complete=true`（前台 600 s 上限必然不够）
2. 「转写 → 纠错 → 索引 → 同步」串成 `pipeline.sh`，`setsid nohup` 脱离会话
3. 挂 **no_agent cron 看门狗**（30–60 分钟一跑，stdout 空即静默）：
   - 进程没了 → 自动重启
   - 全部完成 → 只通知一次（`notified` 标记文件去重）
   - 现成模板：`/root/.hermes/scripts/dl_watchdog.sh`
4. 画质选择这种人工环节配「1 分钟 cron 超时回退」，防止异步通道干等卡死

---

## 三、解决什么问题

### 3.1 原始痛点 → 现在

| 原来的问题 | 现在的做法 | 效果 |
|---|---|---|
| 抖音只给在线播放，没有下载地址 | CDP 拦 API 拿 `play_addr`，多画质可选 | 任意画质直下，不用第三方网站 |
| 长标题导致 `File name too long` | 标题截 50 字 + `sanitize_filename` + 用视频 ID 做目录名 | 再长的标题也不崩 |
| 云端 ASR 按分钟收费，长音频很贵 | 全套本地 CPU 推理，只花电费 | 35 集 15.3 h 音频零 API 成本 |
| Mac 上跑转写又热又耗电 | 全扔 NAS 夜里跑，Mac 只负责看结果 | 用户 Mac 耗电敏感 → 这是主要动机 |
| 转写结果没标点、切得稀碎（26 分钟视频 1098 段） | 按时间窗口并段 / LLM 补标点分段 | 可读性从"文字墙"到能扫读 |
| ASR 专有名词错得离谱（PyTorch→"派套式"、Hugging Face→"Harding Face"） | LLM 纠错 + 平台官方文案（shownotes/歌词）交叉核对 | 深度学习合集 35 集术语修正效果显著（PyTorch 1→23 处） |
| 十几小时的任务中途断了就白跑 | 断点续跑 + cron 看门狗自动重启 | 35 集批处理可无人值守 |
| 笔记整理最花时间（人来写要几小时） | 两版笔记自动生成（语义分段 + 三段式） | 35 集 40.9 万字 12 分钟出完 |
| 整理好的笔记还要手动搬去 Obsidian | 自动 copy 到 vault + 3-way merge 推七牛 | 手机上直接看 |
| 后台进程产出的文件权限 000，用户打不开 | `os.umask(0o022)` + 逐文件 `chmod 644` | 文件 App 里可见可读 |

### 3.2 量化战果（真实跑过的批次）

- **深度学习合集 35 集 / 15.3 小时音频**：转写 7.2 小时（2 路并行）→ 纠错 6 分钟 → 32.3 万字逐字稿；
  可读版再 12 分钟出 40.9 万字。
- **99 分钟中文播客**：逐字稿约 3.3 万字 → 两版笔记 4 分钟出完。
- **3 条 103 分钟英文课**（5.2 小时音频）：3 路并行，约 3 小时墙钟跑完。
- **X 上 2 小时 Karpathy 讲座**：3 片并行 67 分钟转完，142K 字符英文逐字稿 → 中文两版 4 分钟。

---

## 四、踩坑记录与解决方式

> 格式：现象 → 根因 → 解决（★ = 已固化进脚本，不用再踩）

### P1 ★ VAD 把歌声当成"没人说话"
- **现象**：转一首歌，18.6 秒就"完成"，只 1 段，内容是「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」。
- **根因**：`vad_filter=True` 硬编码；Silero VAD 面对持续音乐判不出人声区间，几乎全被切掉，
  模型在极短的残余片段上输出训练集里的高频幻觉句。
- **解决**：歌曲/音乐类改用 `transcribe_song.py`（`vad_filter=False` + `condition_on_previous_text=False`
  + `initial_prompt` 给首句歌词）。**判据：转写"秒完成 + 只有 1 段 + 内容是套话" = 失败，不是成功。**

### P2 ★ medium + `language=zh` 遇英文输出繁体乱码
- **现象**：中文讲的课里夹英文术语，medium 强制 zh 时出现繁体字与错乱。
- **根因**：medium 的中英混合建模弱，被 language 参数强行按中文解码。
- **解决**：英文/中英混合一律 `large-v3`（即使强制 zh 也能正确输出英文）；纯中文短视频才用 medium。

### P3 ★ DeepSeek V4-Flash 是思考型，不关思考就返回空
- **现象**：纠错任务里大批分片 `content=""`，`finish_reason=length`，35 集里一大半失败。
- **根因**：reasoning token 把 `max_tokens` 吃光。
- **解决**：请求体加 `"thinking": {"type": "disabled"}`。同一集 168 s → **8 s**，token 减半，质量不变。

### P4 ★ 长标题 → `[Errno 36] File name too long`
- **现象**：下载直接失败，报文件名过长。
- **根因**：抖音标题含长描述（含 emoji、话题标签），Linux 文件名上限 255 字节。
- **解决**：标题截 50 字 + `sanitize_filename` + 目录用视频 ID；批量命名统一 `NN_短标题_高度p.mp4`。

### P5 ★ 后台进程产物权限 000
- **现象**：脚本报成功，用户在 NAS 文件 App 里看不到文件（或打不开）。
- **根因**：后台进程 umask 077，新建文件 mode 000。
- **解决**：`os.umask(0o022)` + 每个产物 `chmod 644`；目录 `chmod 755`（NAS ACL 会让 mkdir 得到 000）。

### P6 ★ `/usr/bin/python3.11` 触发 lifecycle guard 崩溃
- **现象**：terminal 直接报 `ValueError: embedded null byte`，命令根本没执行。
- **根因**：guard 把带路径的可执行文件当"被引用的脚本"去读，读到二进制里的 NUL 字节当路径。
- **解决**：调用写**裸 `python3.11`**（不带 `/usr/bin/`）；同时已给 guard 加了 NUL 容错。

### P7 ★ 后台进程不继承环境变量
- **现象**：明明 `export HF_HOME=...` 了，后台任务还是去默认路径找模型/超时下载。
- **根因**：`background=true` 起的是新 shell。
- **解决**：`HF_HOME` / `OMP_NUM_THREADS` / `WHISPER_MODEL` 一律内联在命令里。

### P8 ★ 跨文件系统 `os.rename` 报 `Errno 18`
- **现象**：把下载目录（/root）的文件移到工作区（/home）时报 `Invalid cross-device link`。
- **解决**：Python 用 `shutil.move`；shell 用 `mv`（不同卷也能写时复制）。

### P9 ★ 输出目录和文档写的不一致
- **现象**：以为转写结果在 `视频转写工作区/`，其实在 `/root/.hermes/downloads/` 里。
- **根因**：`video_pipeline.py` 调 `transcribe_nas.py` 时**不传输出目录**，脚本默认落在音视频旁边。
- **解决**：查产物先看两处；批量脚本（`transcribe_batch.sh`）才显式建工作区子目录。

### P10 ★ 抖音合集页只有 6 集，滚动无效
- **现象**：合集页怎么翻都只有 6 集预览。
- **根因**：页面永远只请求 `cursor=0&count=6`。
- **解决**：走 `/aweme/v1/web/series/aweme/` 接口，且必须在页面上下文用 `byted_acrawler.frontierSign` 签名后 fetch（裸 fetch → `status_code=5`）。

### P11 抖音登录态约 30 天过期
- **现象**：CDP 下载报 `Could not capture aweme/detail API`，但 Python API 仍能下。
- **解决**：Mac 上跑 `export_cookies.py`（或 Safari 提取脚本）重新导出 `douyin_state.json` 并 scp 到 NAS；
  急用时先用 Python API 兜底。

### P12 中文转写完全没标点
- **现象**：large-v3 + zh 全篇 `。！？` 计数为 0，1.5 万字一整段。
- **解决**：**不要按句号分句**。要么按 ~90 秒时间窗口并段（`make_plain_transcript.py`），
  要么让 LLM 补标点（只许加标点；改字要白名单 + 逐字归一化校验）。

### P13 `read_file` 把纯中文 md 误判为二进制
- **现象**：`read_file` 报 `Binary file - cannot display as text`，以为文件写坏了。
- **真相**：文件是合法 UTF-8、0 个 NUL。是启发式判断误伤。
- **解决**：用 `python3` 读或 `file` 判定，别重写文件。

### P14 汽水音乐不是视频，没有 `ugc_video_id`
- **现象**：按"汽水音乐 → 提取 ugc_video_id → 拼抖音视频 URL"的老流程走，页面里根本没有这个参数。
- **真相**：单曲分享是 `share/track?track_id=`，不是 UGC 视频。
- **解决**：抓 SSR HTML 里的 `douyinvod` 直链（`mime_type=audio_mp4`），
  同时直接把 `<div class="ssr-lyric">` 的官方歌词取出来当准本。

### P15 `cronjob(script=...)` 只认相对路径
- **现象**：传绝对路径直接被拒（`Script path must be relative to ~/.hermes/scripts/`）。
- **解决**：脚本先落到 `~/.hermes/scripts/`，cron 里只写文件名。

### P16 分片转写的时间戳
- **现象**：用 `clip_timestamps` 切片后，合并的时间戳整体偏移。
- **根因**：返回的已经是**绝对时间**，又手动加了 offset。
- **解决**：不要再加 offset；同时知道 `clip_timestamps` 会让 `vad_filter` 失效。

### P17 LLM 生成的 LaTeX 反斜杠被转义成控制字符
- **现象**：笔记里出现 `\t`、`\b` 之类，公式乱码。
- **解决**：交付前 `grep -P '[\x00-\x08\x0b\x0c\x0e-\x1f]'` 扫一遍。

---

## 五、所需软件依赖

### 5.1 系统层

| 组件 | 版本 / 位置 | 必需性 | 说明 |
|---|---|---|---|
| Debian 12 (bookworm) | kernel 6.18.15（UGOS） | 必需 | 系统 Python 3.11.2 在 `/usr/bin/python3.11` |
| Python | 3.11.2，**系统解释器，不用 venv** | 必需 | venv 里 PyAV 的 `libavformat` 缺失 |
| ffmpeg / ffprobe | 7.1.1-Jellyfin，`/usr/bin/` | 必需 | 只用于转 mp3、抽帧、探测时长（转写本身靠 PyAV） |
| rclone | v1.60.1，remote 名 `qiniu` | 可选 | 推送到七牛 Kodo |
| curl / jq / socat | 系统自带 | 必需 | 取数层 |
| Playwright Chromium | `/root/.cache/ms-playwright/chromium-1217` | 抖音必需 | 也可用 CDP 端口模式（`start-chrome-cdp.sh`） |

### 5.2 Python 包（实测版本）

```
faster-whisper==1.2.1      # Whisper 推理封装（分段/VAD/时间戳）
ctranslate2==4.7.1         # 推理后端，int8 CPU
tokenizers==0.23.1         # 分词
onnxruntime==1.25.1        # Silero VAD
av==17.0.1                 # PyAV，直接解 mp4/m4a
numpy==1.24.2
httpx==0.23.3              # 下载器 HTTP
playwright==1.59.0         # 抖音 CDP 抓直链
```

装在 `/usr/local/lib/python3.11/dist-packages`（PEP 668 环境）。
**不需要** torch、whisper.cpp、opencc。

### 5.3 模型资产

| 模型 | 路径 | 体积 | 用途 |
|---|---|---|---|
| faster-whisper-large-v3 | `/root/.hermes/whisper-models/models/models--Systran--faster-whisper-large-v3` | 2.9 GB | 默认（中/英/歌曲/播客） |
| faster-whisper-medium | 同上 `...-medium` | 1.5 GB | 纯中文短视频、追速度 |
| Silero VAD | 随 faster-whisper 包 `assets/silero_vad_v6.onnx` | ~2 MB | 人声切分 |

`HF_HOME=/root/.hermes/whisper-models/models`，且**必须** `local_files_only=True`——
否则会联网校验版本，NAS 网络差时静默挂起（进程 sleep、RSS<5 MB、0% CPU）。
> 备注：`models/hub/` 下 4.4 GB 与 `models/models--*` 是**重复副本**（旧路径遗留），可安全删除。

### 5.4 外部服务与凭据

| 服务 | 用途 | 凭据位置 |
|---|---|---|
| DeepSeek API | 纠错 / 笔记重写（仅文本） | `/root/.hermes/.env` → `DEEPSEEK_API_KEY`（base 同文件 `DEEPSEEK_BASE_URL`） |
| 七牛云 Kodo | 笔记云端备份（Mac 侧 Obsidian 同步用） | rclone remote `qiniu`（`~/.config/rclone/rclone.conf`） |
| 抖音登录态 | 下载 | `/root/.hermes/video_download/douyin_state.json`（约 30 天有效） |
| 小红书登录态 | 抓小红书 | `/root/.hermes/xhs_state.json` |
| 本地代理 | 境外站点（X 等） | `http://127.0.0.1:7890`（mihomo） |

### 5.5 环境变量清单

| 变量 | 默认 | 作用 |
|---|---|---|
| `HF_HOME` | `/root/.hermes/whisper-models/models` | 模型缓存目录 |
| `WHISPER_MODEL` | `medium`（pipeline 默认 `large-v3`） | 模型档位 |
| `WHISPER_LANGUAGE` | `zh` | 语言；空串/`auto` = 自动检测 |
| `WHISPER_BEAM` / `WHISPER_BEST_OF` | 5 / 5 | 解码搜索宽度（降 1 = 提速约 2x） |
| `WHISPER_COND_PREV` | 1 | 是否依赖上文（批量可关，防循环） |
| `OMP_NUM_THREADS` | 4 | CPU 线程数，同时映射到 `cpu_threads` |
| `CORRECT_*` / `NOTES_*` | 见脚本 | 分片大小、并发、max_tokens |
| `CHROME_CDP_URL` | — | 指定已启动的 CDP 浏览器（仅 `video_pipeline.py` 路径） |

### 5.6 关键目录

```
/root/.hermes/
├── workflows/video_pipeline.py                 # 统一入口
├── workflows/douyin_download_only.py           # 只下载
├── video_download/                             # DouYinDownloader 模块 + 登录态
├── whisper-models/models/                      # 模型缓存（8.7 GB）
├── downloads/                                  # 下载落地（用户不可见）
├── skills/hermes/video-transcribe/scripts/transcribe_nas.py   # 唯一转写引擎
└── skills/hermes/video/scripts/                # 批量/纠错/笔记/抽帧/分片脚本

/home/your-user/笔记/
├── 视频转写工作区/{名}/                        # 转写产物（不参与同步）
├── Ai和我的学习笔记/视频/                      # vault，会同步
└── downloads/                                  # DATA_ROOT 非标准时的下载落点

/usr/local/bin/sync-notes.sh                    # 同步到七牛
/usr/local/bin/copy_note_to_vault.sh            # 工作区 → vault
```

### 5.7 从零重建这套系统（迁移清单）

1. 装系统 Python 依赖（PEP 668 环境用 `--break-system-packages` 或 apt 的 pipx 方案）：
   `pip3 install faster-whisper ctranslate2 onnxruntime av httpx playwright`
2. 装 ffmpeg（Debian 12 的 apt 版够用；本机是 Jellyfin 的 7.1.1 build）
3. 拉模型到 `HF_HOME`：`faster-whisper` 首次运行会自动下，或提前 `huggingface-cli download Systran/faster-whisper-large-v3`
   （走 `HF_ENDPOINT=https://hf-mirror.com`）
4. 复制 `~/.hermes/{workflows,video_download,skills/hermes/video*,skills/media/podcast-download-transcribe}` 整个目录树
5. 恢复凭据：`.env` 的 `DEEPSEEK_API_KEY`、rclone 的 `qiniu` remote、抖音/小红书 state 文件
6. 建目录 + 权限：`mkdir -p 视频转写工作区 && chmod 755`
7. 冒烟测试：拿一条 30 秒视频跑 `transcribe_nas.py`，确认产物三件套齐全且权限 644
8. 装 Playwright 浏览器：`playwright install chromium`（无网时用国内镜像或复用 `ms-playwright` 缓存目录）

---

## 六、常用命令速查

```bash
# 抖音链接 → 下载 + 转写（large-v3）
python3.11 /root/.hermes/workflows/video_pipeline.py "<完整URL>" --model large-v3

# 应急（文件名超长 / CDP 失效）：Python API 直连
OMP_NUM_THREADS=4 python3.11 \
  /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py \
  --url "<完整URL>" --quality 0 --model large-v3 --lang zh

# 已有文件只转写
HF_HOME=/root/.hermes/whisper-models/models WHISPER_MODEL=large-v3 \
WHISPER_LANGUAGE=zh OMP_NUM_THREADS=4 python3.11 \
  /root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py "<文件>" "<输出目录>"

# 目录批量（断点续跑；第 4 参 1/2、2/2 开两路）
OMP_NUM_THREADS=4 bash /root/.hermes/skills/hermes/video/scripts/transcribe_batch.sh \
  "<视频目录>" "<输出根>" large-v3

# 纠错 → 逐字稿版
python3.11 /root/.hermes/skills/hermes/video/scripts/correct_transcripts.py \
  --transcript-dir "<工作区>/{合集}" --out "<vault>/视频/{合集}" --episodes "<episodes.json>"

# 可读笔记版
python3.11 /root/.hermes/skills/hermes/video/scripts/notes_from_transcripts.py \
  --src-dir "<逐字稿目录>" --out "<新笔记目录>" --episodes "<episodes.json>"

# 抽帧 + 带图整理版
python3.11 /root/.hermes/skills/hermes/video/scripts/extract_slides.py \
  --video "<mp4>" --out-dir "<图目录>" --prefix 05 --scene 0.14 --min-gap 8 --max-frames 34 --sheet "<联系表.jpg>"

# 入库 + 同步
bash /usr/local/bin/sync-notes.sh    # 注意：必须用 bash，日志在 /var/log/sync-notes.log
```

---

## 七、已知限制与待优化

1. **无说话人分离**：多人内容只能靠语义和官方 shownotes 判断谁在说。
2. **`transcribe_nas.py` 无进度输出**：长音频只能靠 `ps` 观察，建议加 `--progress` 打印已处理秒数/ETA（`transcribe_en.py` 已有）。
3. **`models/hub/` 冗余 4.4 GB**：可删。
4. **转写输出目录隐式依赖输入路径**（§P9）：建议给 `transcribe_nas.py` 加 `--out` 显式参数。
5. **`correct_transcripts.py` 的 `--episodes` 默认值指向旧批次**（`/root/.hermes/tmp/dl_collection/`），新批次必须显式传，否则索引/标题串档。
6. **歌曲转写**目前是临时脚本（`/root/.hermes/downloads/qishui/transcribe_song.py`），建议并入 skill 的 `scripts/`。
7. **`视频/*.md` 防重推机制**导致"改过的旧文件不会被重新上传"，只能手动 rclone 补推。
