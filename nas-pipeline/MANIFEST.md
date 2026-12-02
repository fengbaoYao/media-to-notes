# 文件清单（MANIFEST）

共 **78** 个文件，**477 KB**。路径均为包内相对路径，`files/` 下按目标机绝对路径镜像。

## ① 核心转写引擎（必需）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py` | 5.3 KB | ★ 唯一转写引擎（faster-whisper int8/VAD，无 argparse，只读环境变量） |
| `files/root/.hermes/downloads/qishui/transcribe_song.py` | 1.7 KB | ★ 纯音乐：关 VAD + 不依赖上文，防 VAD 把歌声吃掉导致 0 段 |
| `files/root/.hermes/skills/hermes/video/scripts/x_video_shard.py` | 1.4 KB | 长视频按时间片切开转写（绕开显存/时长问题） |
| `files/root/.hermes/skills/hermes/video/scripts/x_video_shard_run.sh` | 1.0 KB | 分片批量调度（多路 nohup） |
| `files/root/.hermes/skills/hermes/video/scripts/x_video_merge.py` | 2.1 KB | 分片结果合并 + 时间戳偏移校正 |

## ② 批量与看护（必需）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/hermes/video/scripts/transcribe_batch.sh` | 3.2 KB | ★ 目录批量转写，断点续跑，第 4 参 1/2、2/2 可开两路 |
| `files/root/.hermes/scripts/transcribe_en.py` | 3.5 KB | 英文课程专用参数（language=en + 术语提示），非纯英文别用 |
| `files/root/.hermes/scripts/dl_watchdog.sh` | 1.7 KB | 深度学习合集全链路看门狗（Hermes no_agent cron） |
| `files/root/.hermes/scripts/xhs_transcribe_watchdog.sh` | 1.7 KB | 目录批量转写看门狗（进程死/失败/25min 无进度才报） |
| `files/root/.hermes/scripts/watch_jqg_jiang.sh` | 1.5 KB | 单条长音频看门狗（示例，含 PID/STATE 写法） |
| `files/root/.hermes/scripts/watch_podcast_today.sh` | 1.6 KB | 单条播客看门狗（示例） |
| `files/root/.hermes/skills/media/podcast-download-transcribe/templates/watch_transcribe.sh` | 2.2 KB | 通用看门狗模板：复制成 scripts/watch_<短名>.sh 改 4 个变量 |

## ③ 后处理：纠错 / 笔记 / 抽帧（必需）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/hermes/video/scripts/correct_transcripts.py` | 13.1 KB | LLM 纠错 → 逐字稿（读 /root/.hermes/.env 的 DEEPSEEK_API_KEY） |
| `files/root/.hermes/skills/hermes/video/scripts/notes_from_transcripts.py` | 15.0 KB | 批量：逐字稿 → 语义分段笔记版 |
| `files/root/.hermes/skills/hermes/video/scripts/notes_model_version.py` | 13.2 KB | 三段式课程笔记（含抽帧图注，最重的后处理） |
| `files/root/.hermes/skills/hermes/video/scripts/extract_slides.py` | 5.1 KB | 按画面变化抽帧，供笔记配图 |
| `files/root/.hermes/skills/hermes/video/scripts/x_notes_zh.py` | 13.8 KB | 单条视频笔记整理（X/长视频，中文） |
| `files/root/.hermes/skills/media/podcast-download-transcribe/scripts/podcast_notes_zh.py` | 14.8 KB | 播客笔记整理 |
| `files/root/.hermes/skills/media/podcast-download-transcribe/scripts/make_plain_transcript.py` | 4.8 KB | 只出纯原文全文（不做 AI 笔记） |
| `files/root/.hermes/skills/media/podcast-download-transcribe/scripts/merge_taici_paragraphs.py` | 5.1 KB | 把碎句合并成自然段落（台词稿） |

## docs（2 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `docs/NAS转写管线说明.md` | 15.6 KB |  |
| `docs/NAS转写系统说明.md` | 27.5 KB |  |

## files/root/.hermes（2 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/start-chrome-debug.sh` | 1.1 KB | 同上，持久 profile 变体（首次手动登录抖音） |
| `files/root/.hermes/sync_files.py` | 30.7 KB | ★ 3-way merge 同步引擎（import boto3，读 rclone.conf 的 [qiniu]） |

## ~/.hermes/skills/hermes/video（1 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/hermes/video/SKILL.md` | 56.0 KB | Skill 说明（触发条件/流程/坑），Hermes 会自动加载 |

## ~/.hermes/skills/hermes/video/references（11 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/hermes/video/references/background-process-pitfalls.md` | 5.1 KB | 后台进程坑（权限 000、环境变量不继承） |
| `files/root/.hermes/skills/hermes/video/references/cdp-api-fallback.md` | 2.5 KB | CDP 失效时的 API 兜底 |
| `files/root/.hermes/skills/hermes/video/references/domestic-mirrors.md` | 0.8 KB | 国内镜像（HF/pip/npm） |
| `files/root/.hermes/skills/hermes/video/references/douyin-url-resolution.md` | 2.5 KB | 抖音分享文本 → 真实 URL |
| `files/root/.hermes/skills/hermes/video/references/model-selection-guide.md` | 2.2 KB | 模型档位怎么选 |
| `files/root/.hermes/skills/hermes/video/references/nas-cdp-setup.md` | 2.7 KB | Chrome CDP 配置 |
| `files/root/.hermes/skills/hermes/video/references/nas-direct-transcribe.md` | 3.5 KB | NAS 直转（不下载）用法 |
| `files/root/.hermes/skills/hermes/video/references/share-text-url-extraction.md` | 1.3 KB | 从分享文案抠链接 |
| `files/root/.hermes/skills/hermes/video/references/sync-files.md` | 0.8 KB | 同步脚本说明 |
| `files/root/.hermes/skills/hermes/video/references/whisper-model-loading-debug.md` | 3.6 KB | 模型静默挂起排查 |
| `files/root/.hermes/skills/hermes/video/references/whisper-performance-tuning.md` | 2.5 KB | beam/best_of/线程 提速 |

## ~/.hermes/skills/hermes/video/scripts（7 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/hermes/video/scripts/douyin_collection.py` | 11.0 KB | 抖音合集枚举 + 批量下载（合集页只给 6 集时要滚动兜底） |
| `files/root/.hermes/skills/hermes/video/scripts/douyin_user_posts.py` | 10.3 KB | 博主主页作品枚举 + 下载 |
| `files/root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py` | 8.2 KB | 应急通道：Playwright/CDP 失效时直连 API 下载并转写 |
| `files/root/.hermes/skills/hermes/video/scripts/refresh_douyin_cookies.py` | 5.4 KB | 从 Mac 浏览器同步抖音 cookie 到 NAS（30 天过期） |
| `files/root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh` | 3.3 KB | 启动 headless Chrome + CDP 9222（video_pipeline.py 前置） |
| `files/root/.hermes/skills/hermes/video/scripts/xhs_download.py` | 6.8 KB | 小红书下载（依赖 xhs_state.json 登录态） |
| `files/root/.hermes/skills/hermes/video/scripts/xhs_make_state.py` | 2.7 KB | 把浏览器 cookie 串转成小红书 state 文件 |

## ~/.hermes/skills/media/podcast-download-transcribe（1 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/media/podcast-download-transcribe/SKILL.md` | 22.4 KB | Skill 说明（触发条件/流程/坑），Hermes 会自动加载 |

## ~/.hermes/skills/media/podcast-download-transcribe/references（2 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/media/podcast-download-transcribe/references/nas-whisper-engine.md` | 4.2 KB | 引擎权威速查：硬件/依赖/模型体积/吞吐基准 |
| `files/root/.hermes/skills/media/podcast-download-transcribe/references/xiaoyuzhou-download.md` | 4.0 KB | 小宇宙单集下载 |

## ~/.hermes/skills/media/podcast-download-transcribe/scripts（1 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/skills/media/podcast-download-transcribe/scripts/transcribe_en.py` | 4.1 KB | 英文课程专用参数（language=en + 术语提示），非纯英文别用 |

## ~/.hermes/video_download（17 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/video_download/__init__.py` | 1.2 KB |  |
| `files/root/.hermes/video_download/demo_api.py` | 4.2 KB | demo（调试用，可选） |
| `files/root/.hermes/video_download/demo_debug.py` | 3.0 KB | demo（调试用，可选） |
| `files/root/.hermes/video_download/demo_douyin.py` | 4.8 KB | demo（调试用，可选） |
| `files/root/.hermes/video_download/demo_downloadable.py` | 8.1 KB | demo（调试用，可选） |
| `files/root/.hermes/video_download/demo_metadata.py` | 4.6 KB | demo（调试用，可选） |
| `files/root/.hermes/video_download/demo_selective.py` | 8.8 KB | demo（调试用，可选） |
| `files/root/.hermes/video_download/download_douyin.py` | 2.2 KB | CLI：单条抖音下载 |
| `files/root/.hermes/video_download/download_nas.py` | 4.4 KB | NAS 落点下载封装 |
| `files/root/.hermes/video_download/downloader.py` | 7.4 KB | HTTP 下载器（httpx，分片/续传） |
| `files/root/.hermes/video_download/exceptions.py` | 0.6 KB | 下载器异常类型 |
| `files/root/.hermes/video_download/export_cookies.py` | 6.6 KB | 导出浏览器 cookie |
| `files/root/.hermes/video_download/get_quality_options.py` | 1.7 KB | 列可选清晰度 |
| `files/root/.hermes/video_download/models.py` | 3.7 KB | ResourceType 等数据模型 |
| `files/root/.hermes/video_download/playwright_manager.py` | 5.1 KB | Playwright 生命周期管理（登录态持久化 profile） |
| `files/root/.hermes/video_download/select_quality.py` | 2.9 KB | 按序号/大小选清晰度 |
| `files/root/.hermes/video_download/utils.py` | 1.6 KB | 文件名净化、去重、格式化 |

## ~/.hermes/video_download/platforms（2 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/video_download/platforms/__init__.py` | 0.1 KB |  |
| `files/root/.hermes/video_download/platforms/douyin.py` | 7.6 KB | DouYinDownloader：直链接口 + 画质选项 + 登录态 |

## ~/.hermes/workflows（10 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/root/.hermes/workflows/copy_note_to_vault.sh` | 0.5 KB | ★ 工作区 *_笔记*.md → vault 视频目录（/usr/local/bin 版本，推荐） |
| `files/root/.hermes/workflows/cron_download_transcribe.py` | 5.7 KB | 定时：下载 + 转写（无 CC 字幕兜底） |
| `files/root/.hermes/workflows/cron_read_transcript.py` | 0.7 KB | 定时：读转写结果并回报 |
| `files/root/.hermes/workflows/cron_transcribe_only.py` | 4.3 KB | 定时：只转写 downloads/ 里的新文件 |
| `files/root/.hermes/workflows/douyin_download_images.py` | 3.3 KB | 抖音图文帖下载（原在 workflows/，不在 scripts/） |
| `files/root/.hermes/workflows/douyin_download_only.py` | 2.5 KB | 只下载抖音（不进转写） |
| `files/root/.hermes/workflows/douyin_pipeline.sh` | 0.7 KB | video_pipeline.py 的 shell 包装 |
| `files/root/.hermes/workflows/download_claude_video.py` | 4.2 KB | 同上，Claude 视频变体（一次性脚本） |
| `files/root/.hermes/workflows/download_new_video.py` | 4.2 KB | 单条新视频：下载 + large-v3 转写（一次性脚本） |
| `files/root/.hermes/workflows/video_pipeline.py` | 16.9 KB | 统一入口：链接 → 下载 → 转写 → 笔记（需 Chrome CDP） |

## /usr/local/bin（2 个）

| 包内路径 | 大小 | 用途 |
|---|---|---|
| `files/usr/local/bin/copy_note_to_vault.sh` | 0.9 KB | ★ 工作区 *_笔记*.md → vault 视频目录（/usr/local/bin 版本，推荐） |
| `files/usr/local/bin/sync-notes.sh` | 1.7 KB | ★ vault ↔ 七牛 Kodo 同步（crontab 0:00 定时） |

---

**★ = 迁移必测**；其余可按需取舍。原机上 `~/.hermes/workflows/copy_note_to_vault.sh` 是 `/usr/local/bin` 版本的旧拷贝（已废弃），也一并留在包里备查。
