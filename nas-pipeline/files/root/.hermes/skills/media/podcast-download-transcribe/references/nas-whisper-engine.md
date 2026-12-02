# NAS Whisper 引擎速查（本机实测事实表）

2026-12-01 全量核对（读脚本 + 查版本 + 实跑）。`video` / 本 skill 共用的那套转写引擎的真实全貌。
给用户的长文版本另存在 `/home/your-user/笔记/NAS转写管线说明.md`。

## 引擎

`/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py`（152 行）

- **只读环境变量，没有 argparse**：`HF_HOME` / `WHISPER_MODEL`（默认 medium）/ `WHISPER_LANGUAGE`（默认 zh，空串=auto）/
  `WHISPER_BEAM`（默认 5）/ `WHISPER_BEST_OF` / `WHISPER_COND_PREV` / `OMP_NUM_THREADS`
- `WhisperModel(size, device="cpu", compute_type="int8", local_files_only=True, cpu_threads=OMP_NUM_THREADS)`
- `transcribe(language=…, beam_size=5, best_of=5, condition_on_previous_text=True, vad_filter=True)`
- 输出目录 = `dirname(音视频)`（不传第二参数时）→ 单条 pipeline 的产物常落在 `/root/.hermes/downloads/`
- 产物：`_转写.json`（`[{start,end,text}]` 秒）、`_台词.md`、`_AI提示词.md`

## 硬件 / 依赖（无 GPU、无 torch）

- Intel Pentium Gold 8505（1P+4E / 5 核 6 线程，AVX2+FMA，**无 AVX-512**）、15 GB RAM、Debian 12、ffmpeg 7.1.1-Jellyfin
- `/usr/bin/python3.11` + `/usr/local/lib/python3.11/dist-packages`（**不用 venv**，venv 缺 libavformat）
- faster-whisper 1.2.1 / ctranslate2 4.7.1 / onnxruntime 1.25.1（Silero VAD）/ av 17.0.1 / tokenizers 0.23.1 / numpy 1.24.2

## 模型缓存 `/root/.hermes/whisper-models/models`

- `models--Systran--faster-whisper-large-v3` 2.9 GB（默认）、`…-medium` 1.5 GB、`…-distil-large-v3` 24 KB 空壳不可用
- `models/hub/` 下同名副本 4.4 GB **完全重复**（旧双路径遗留），删掉不影响运行
- 必须 `local_files_only=True`，否则联网校验版本，网络差时静默挂起（sleep / RSS<5MB / 0% CPU）

## 吞吐（本机实测，别按 1.6x 估）

| 配置 | 吞吐 |
|---|---|
| medium, 4 线程, int8 | ≈1.0x 实时 |
| large-v3, beam5, 4 线程 | 0.5–0.7x（139s 歌 → 250s） |
| large-v3 + beam1/best_of1/cond_prev0 | 1.79x |
| 2 路分片 × 各 2 线程 | 2.09x 合计 |
| 3 路并行 × 各 2 线程 | 每路 0.60–0.62x |
| 112 min 播客单路 | 177 min（1.05x） |

单进程 RSS 2–2.5 GB；3 个进程同时冷启动会吃满 15 GB 触发 swap → 交错 75s 启动。

## 坑（引擎层面）

1. **传 CLI 参数会被静默吞掉**：`transcribe_nas.py --model large-v3` 不报错，但日志第一行仍打印 `Loading medium...`。
   验收标准就是看这一行；要换模型必须 `WHISPER_MODEL=large-v3 …` 前缀。
2. **VAD 会吃掉歌声**：纯歌曲整首被判非人声 → 只出 1 段，且内容是幻觉句（实测「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」，
   18.6s 就"跑完"）。看到"1 段即成功"要当失败。歌曲：`vad_filter=False` + `condition_on_previous_text=False` +
   `initial_prompt` 给首句歌词（样例 `/root/.hermes/downloads/qishui/transcribe_song.py`），139s 歌 large-v3/beam5 ≈ 250s。
3. **medium + `language=zh` 遇英文 = 繁体乱码**；large-v3 强制 zh 也能正确出英文。
4. **中文转写没有标点**（`。！？` 计数 0）→ 按时间窗口分段，或交给 LLM 后加标点（只许加标点 + 逐字校验）。
5. **运行期零进度输出**：`Starting (...)` 之后可能两小时无日志，判断活着看 `ps -o pid,etime,time,%cpu,rss`，
   CPU 时间持续涨即正常，**别因日志静止 kill 重跑**。
6. **`background=true` 不继承环境变量** → `HF_HOME`/`OMP_NUM_THREADS`/`WHISPER_MODEL` 必须内联在命令里。
7. 后台产物权限 000（umask）→ 脚本已 `umask(0o022)` + `chmod 644`；自己写的新脚本照抄。

## 批量 / 长任务

- 批量：`skills/hermes/video/scripts/transcribe_batch.sh <视频目录> <输出根> [模型] [分片 k/n]`（有 `_转写.json` 即 SKIP，可断点续跑）
- 超长视频：`x_video_shard.py` + `x_video_shard_run.sh`（3 片×2 线程，间隔 75s 交错）+ `x_video_merge.py`；
  `clip_timestamps` 返回**绝对时间**（不要再加 offset）且会让 `vad_filter` 失效
- 十几小时的任务：串成 `pipeline.sh` 后台跑 + 30–60 分钟 `no_agent` cron 看门狗（空 stdout 静默，进程死了 `setsid nohup` 重启）
