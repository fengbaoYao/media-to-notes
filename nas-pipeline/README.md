# 转写系统迁移包 · transcribe-migration-20261202

从 NAS（`DXP4800PLUS`，UGOS / Debian 12，kernel 6.18.15）导出的**代码 + 配置模板 + 迁移文档**，
用于在新机器上原样重建这套「下载 → 转写 → 纠错 → 笔记 → 入库 → 云同步」管线。

- **78 个文件 / 476 KB**，`files/` 下按目标机**绝对路径**镜像，`rsync -a files/ /` 即还原
- **不含**：模型权重、`.env`、抖音/小红书登录态、rclone 凭据、任何媒体与日志产物（清单见 §9）
- 逐文件用途见 **`MANIFEST.md`**；完整性校验见 **`CHECKSUMS.sha256`**

---

## 0. 快速开始

```bash
tar xzf transcribe-migration-20261202.tar.gz && cd transcribe-migration-20261202

sudo bash verify-package.sh        # 包自检：语法 / 敏感文件 / 校验和
sudo bash install.sh --dry-run     # 先看会往哪写
sudo bash install.sh               # 还原代码 + 装依赖 + 建目录权限

cp .env.example /root/.hermes/.env && vi /root/.hermes/.env   # 填 DEEPSEEK_API_KEY
bash fetch-models.sh               # 拉 large-v3（≈2.9 GB，走 hf-mirror）
bash smoke-test.sh  /path/to/有人声的30秒视频.mp4
```

新机器**用户名或数据根不同**时，装之前先跑：

```bash
bash retarget.sh /home/<新用户> --apply        # 只换家目录（数据根仍 /root/.hermes）
bash retarget.sh /home/<新用户> /opt/hermes --apply   # 两个都换
```

---

## 1. 包里有什么

```
transcribe-migration-20261202/
├── README.md                  ← 本文件
├── MANIFEST.md                ← 78 个文件逐个用途
├── manifest.json              ← 机器可读清单（源路径 + 大小 + sha256）
├── CHECKSUMS.sha256
├── requirements.txt           ← 版本锁定（与 NAS 实测一致）
├── .env.example               ← 凭据模板（真实 .env 绝不进包）
├── rclone.conf.example        ← 七牛 Kodo remote 模板
├── install.sh                 ← 还原代码 + pip + 目录权限（支持 --dry-run）
├── fetch-models.sh            ← 走 hf-mirror 下模型
├── smoke-test.sh              ← 冒烟：依赖/模型/转写/产物权限（--doctor 只体检）
├── verify-package.sh          ← 包自检 + 明文密钥扫描
├── retarget.sh                ← 批量改硬编码路径（预览/--apply）
├── files/                     ← 按目标机绝对路径镜像
│   ├── root/.hermes/
│   │   ├── sync_files.py                      ← 3-way merge 同步引擎（boto3）
│   │   ├── start-chrome-debug.sh
│   │   ├── workflows/                         ← 统一入口 + 取数 + 定时脚本（10 个）
│   │   ├── video_download/                    ← DouYinDownloader 等（18 个 .py，不含 state）
│   │   ├── scripts/                           ← 批量/看护（5 个）
│   │   ├── downloads/qishui/transcribe_song.py
│   │   └── skills/
│   │       ├── hermes/video/                  ← SKILL.md + 10 篇 references + 15 个 scripts
│   │       ├── hermes/video-transcribe/scripts/transcribe_nas.py   ← 唯一转写引擎
│   │       └── media/podcast-download-transcribe/  ← 播客/音乐（SKILL + scripts + templates）
│   └── usr/local/bin/{copy_note_to_vault.sh, sync-notes.sh}
├── cron/
│   ├── crontab.txt            ← 系统 crontab（sync-notes 每日 0:00）
│   └── hermes-cron.md         ← Hermes no_agent 看门狗怎么重建（含 script= 相对路径坑）
└── docs/
    ├── NAS转写系统说明.md      ← 权威文档（能力/架构/17 个坑/依赖/迁移 8 步）
    ├── NAS转写管线说明.md      ← 脚本参数细节
    └── hardcoded-paths.txt    ← 36 个文件里 120 处硬编码路径的逐行清单
```

---

## 2. 你点名的清单 → 包内位置

| # | 你列的 | 包内位置 | 状态 |
|---|---|---|---|
| 1 | `skills/hermes/video-transcribe/scripts/transcribe_nas.py` | `files/root/.hermes/skills/hermes/video-transcribe/scripts/` | ✅ 唯一引擎（5.3 KB） |
| 2 | `skills/hermes/video/scripts/` 整个目录 | `files/root/.hermes/skills/hermes/video/scripts/` | ✅ 15 个 .py/.sh，另补 3 个你没列的（见 §3） |
| 3 | 批量与分片：`transcribe_batch.sh`、`x_video_shard*.py`、`x_video_merge.py` | 同上 | ✅ 全在 |
| 4 | 抽帧与后处理：`extract_slides` / `correct_transcripts` / `notes_from_transcripts` / `notes_model_version` / `x_notes_zh` / `podcast_notes_zh` / `make_plain_transcript` | `video/scripts/` + `podcast…/scripts/` | ✅ 全在，**注意有 2 个原属 podcast skill**（`podcast_notes_zh.py`、`make_plain_transcript.py`） |
| 5 | 平台辅助：`download_and_transcribe` / `douyin_collection` / `douyin_user_posts` / `douyin_download_images` | `video/scripts/` 三个 + `workflows/douyin_download_images.py` | ⚠️ 路径修正：`douyin_download_images.py` 实际在 **`workflows/`**，不在 `scripts/` |
| 6 | `scripts/`：`transcribe_en.py`、`dl_watchdog.sh`、`xhs_transcribe_watchdog.sh`、`templates/watch_transcribe.sh` | `files/root/.hermes/scripts/` + podcast skill `templates/` | ✅ 全在，另送 `watch_jqg_jiang.sh`、`watch_podcast_today.sh` |
| 7 | `downloads/qishui/transcribe_song.py` | `files/root/.hermes/downloads/qishui/` | ✅ 只这一个 `.py`，同目录音视频/歌词产物没打 |
| 8 | `workflows/video_pipeline.py`、`douyin_download_only.py` | `files/root/.hermes/workflows/` | ✅ 另送 `cron_*.py`、`douyin_pipeline.sh`、`download_new_video.py`、`download_claude_video.py`、`douyin_download_images.py` |
| 9 | `video_download/` 的 `.py` 模块（DouYinDownloader 等） | `files/root/.hermes/video_download/` | ✅ 18 个 .py（含 `platforms/douyin.py`、`playwright_manager.py`） |
| 10 | `skills/media/podcast-download-transcribe/` 整目录 | `files/root/.hermes/skills/media/podcast-download-transcribe/` | ✅ 7 个文件（SKILL + 2 references + 4 scripts + 1 template） |
| 11 | `/usr/local/bin/copy_note_to_vault.sh`、`sync-notes.sh` | `files/usr/local/bin/` | ✅ 保留 755 权限位 |
| 12 | `sync_files.py`（你提了但没给路径） | `files/root/.hermes/sync_files.py` | ✅ **补齐**：实际在 `/root/.hermes/sync_files.py`，`sync-notes.sh` 硬编码调它 |

---

## 3. 原清单没提、但缺了就跑不动 / 会踩坑的东西（我补的）

| 补充项 | 为什么必须有 |
|---|---|
| **`sync_files.py`** | `sync-notes.sh` 第 13 行 `SYNC_ENGINE="/root/.hermes/sync_files.py"`；没有它 Obsidian 同步直接失败 |
| **`requirements.txt`（版本锁定）** | `faster-whisper / ctranslate2 / av` 三件套版本强耦合，装新版会报 libavformat、VAD 或 tokenizer 错 |
| **`.env.example`** | 5 个后处理脚本都读 `/root/.hermes/.env`，缺 key 直接 `sys.exit`；模板里写清了 V4-Flash 必须关思考 |
| **`rclone.conf.example`** | `sync_files.py` 自己解析 `[qiniu]` 段的 `access_key_id/secret_access_key/endpoint`，字段名不能改 |
| **`install.sh / fetch-models.sh / smoke-test.sh / verify-package.sh`** | 把「迁移 8 步」变成可执行；smoke 会自己抓 644 权限和 0 段这两个经典故障 |
| **`retarget.sh`** | 36 个文件、120 处写死 `/root/.hermes` 和 `/home/your-user`，手工改必漏 |
| **`docs/hardcoded-paths.txt`** | 逐行列出所有硬编码位置，review 用 |
| **`start-chrome-cdp.sh` / `start-chrome-debug.sh`** | `video_pipeline.py` 这条路必须先起 CDP 9222 |
| **`refresh_douyin_cookies.py` / `xhs_make_state.py`** | 登录态 30 天过期后的续期通路，迁移后第一件事就用得上 |
| **`start-chrome-debug.sh`（`~/.hermes` 根目录版）** | 持久 profile 变体，首次手动登录抖音用 |
| **`cron/crontab.txt` + `cron/hermes-cron.md`** | 系统 crontab 只有一行但必须记得；Hermes 看门狗是"临时任务"，不备份就得重建 |
| **两份历史文档（`docs/`）** | 17 个坑的原始记录，迁移时对照着排错最快 |

---

## 4. 新机器要改的路径

`retarget.sh` 能自动改前两个前缀；第三个（vault 名）通常要人工确认。

| 常量 | NAS 值 | 出现位置 |
|---|---|---|
| 家目录 | `/home/your-user` | 36 个 .py/.sh 里 120 处（含工作区 / vault / 抖音落点）；连 md 文档共 47 个文件 |
| 数据根 | `/root/.hermes` | 同上（HF_HOME、state、tmp、脚本互相 import 的 sys.path） |
| vault | `…/笔记/Ai和我的学习笔记` | `sync_files.py`、`sync-notes.sh`、`copy_note_to_vault.sh`、几个 cron_*.py |
| 工作区 | `…/笔记/视频转写工作区` | 转写产物落点，`mkdir -p` 即可 |

```bash
bash retarget.sh /home/alice /opt/hermes        # 先预览：会列出受影响文件与处数
bash retarget.sh /home/alice /opt/hermes --apply
```

改完后 `install.sh` 会照新路径还原。**注意**：`video_pipeline.py` 的 `DATA_ROOT` 已支持
`HERMES_DATA_ROOT` 环境变量，但多数脚本是写死的——所以还是得跑 retarget。

---

## 5. 凭据与登录态（包里没有，必须单独搬）

| 需要什么 | 放哪 | 怎么来 |
|---|---|---|
| `DEEPSEEK_API_KEY`（+ `DEEPSEEK_BASE_URL`） | `/root/.hermes/.env` | 从旧机 `.env` 手抄，或新申请；模板见 `.env.example` |
| 七牛 Kodo AK/SK | `~/.config/rclone/rclone.conf` 的 `[qiniu]` 段 | 七牛控制台 → 密钥管理；模板见 `rclone.conf.example`，验 `rclone lsd qiniu:nas-transcripts` |
| 抖音登录态（≈30 天有效） | `/root/.hermes/video_download/douyin_state.json` | 直接 scp 旧机文件；过期就用 `refresh_douyin_cookies.py`（Mac 侧浏览器导出）或 `start-chrome-debug.sh` 手动登录一次 |
| 小红书 state | `/root/.hermes/xhs_state.json` | 旧机文件 scp；或 `xhs_make_state.py --cookie "a1=…; web_session=…"` |
| 境外站点代理 | `http://127.0.0.1:7890` | 仅 X/YouTube 路径需要；没有就只跑国内平台 |

> 登录态属于"拷了就能用、但绝不进代码包"的东西。**不要**把 `chrome-profile/`、`cookies/`、`rclone.conf` 一并塞进 tar 传群。

---

## 6. 运行环境

| 项 | NAS 实测 | 说明 |
|---|---|---|
| OS | Debian 12 (UGOS)，kernel 6.18.15 | 普通 Debian/Ubuntu 也行 |
| Python | **`/usr/bin/python3.11` 系统解释器** | **不要用 venv**：venv 里 PyAV 找不到 `libavformat`，转写直接崩（P6） |
| pip 模式 | PEP 668 → `--break-system-packages` | `install.sh` 已带 |
| ffmpeg | 7.1.1-Jellyfin | 只用于转 mp3、抽帧、探时长；Debian apt 的 5.1 也够 |
| Playwright | chromium-1217（`~/.cache/ms-playwright`） | 抖音取直链 / 小红书需要；无网时可直接拷缓存目录 |
| CPU/内存 | 实测 4 线程 int8，large-v3 ≈ 0.9× 实时 | `OMP_NUM_THREADS=4`；并发两路就把它拆成 2+2 |
| Python 包 | 见 `requirements.txt` | faster-whisper 1.2.1 / ctranslate2 4.7.1 / av 17.0.1 / boto3 1.43.4 … |
| 模型 | large-v3 2.9 GB、medium 1.5 GB | `HF_HOME=/root/.hermes/whisper-models/models`，目录名必须是 `models--Systran--faster-whisper-large-v3` |

两个致命细节：

1. 所有转写脚本都带 `local_files_only=True`。模型不在 `HF_HOME` 里时**不会报错**，而是
   进程静默挂起（RSS < 5 MB、0% CPU）——看起来像卡死（见 `references/whisper-model-loading-debug.md`）。
2. `HF_HOME` 必须 export 到子进程；后台 `nohup` 不继承你当前 shell 的临时变量（P7）。
3. **本机 Hermes 终端的 umask 是 `0777`**：用 shell 重定向/`tar`/`mkdir` 新建的东西一律 `000`，
   看起来"文件存在但打不开"。打包、解包之后各跑一次
   `chmod -R u+rwX,go+rX <目录> && find <目录> -type d -exec chmod 755 {} +`，
   `verify-package.sh` 第 3b 步会替你查（转写脚本内部自带 `os.umask(0o022)`，所以转写产物是 644）。

---

## 7. 定时任务

- **系统 crontab**（`cron/crontab.txt`）：`0 0 * * * /usr/local/bin/sync-notes.sh`，日志 `/var/log/sync-notes.log`
- **Hermes cron**（`cron/hermes-cron.md`）：转写看门狗都是 `no_agent` 的一次性任务，交付后即删，
  所以没有可备份的配置；重建时 `script=` **只能传文件名**（必须放 `~/.hermes/scripts/`），绝对路径会被拒（P15）
- 迁移后**不要**直接抄 `sync_files.db`（3-way merge 的本地状态库）：新机首跑先
  `python3 /root/.hermes/sync_files.py --dry-run` 看差异，确认不会被覆盖再正式同步

---

## 8. 验收：5 个台阶

```bash
# ① 依赖 + 模型 + 引擎在位（不转写）
bash smoke-test.sh --doctor

# ② 真转一段（期望 {名}_转写.json / _台词.md / _AI提示词.md 三件套，权限 644，段数 > 0）
bash smoke-test.sh /path/to/30s.mp4

# ③ LLM 后处理（验证 .env 的 key 与「V4-Flash 关思考」参数）
python3.11 /root/.hermes/skills/hermes/video/scripts/x_notes_zh.py \
  --transcript-json "/path/to/30s_转写.json" --out /tmp/notes_test.md --title "冒烟测试"

# ④ 入库
/usr/local/bin/copy_note_to_vault.sh      # 期望把 *_笔记*.md 拍平进 vault/视频/

# ⑤ 云同步（先 dry-run，别直接推）
python3 /root/.hermes/sync_files.py --vault "/home/your-user/笔记/Ai和我的学习笔记" --dry-run
rclone lsd qiniu:nas-transcripts
```

判定标准：**没报错** + 三件套齐全 644 + 段数 > 0 + dry-run 里没有意外的"删除/覆盖"动作。

> 打包当天在 NAS 上实测（5.2 MB / ≈5 分钟中文视频，large-v3，4 线程）：
> 模型加载 6.2 s、转写 300 s、**98 段**、三件套全部 644 —— 即上面 ② 的基线。

---

## 9. 故意没打进包的东西

| 排除项 | 原因 | 迁移时怎么办 |
|---|---|---|
| `/root/.hermes/.env` | 含 `DEEPSEEK_API_KEY` | 手抄或新申请 |
| `douyin_state.json`、`xhs_state.json` | 登录态 / Cookie | 单独 scp，别走群文件 |
| `~/.config/rclone/rclone.conf`（七牛 AK/SK）、`cookies/`、`chrome-profile/` | 凭据 + 浏览器缓存 | 新机重建（模板已给） |
| `~/.hermes/whisper-models/`（8.7 GB，含 4.4 GB 重复副本） | 模型权重 | `bash fetch-models.sh` 重下（2.9 GB） |
| `~/.hermes/downloads/` | 视频/音频/日志产物 | 不需要 |
| `~/.hermes/tmp/` | 分片、探针 bin、中间 json | 不需要（脚本会重建） |
| `__pycache__/`、`.DS_Store`、`cron_job.log`、`sync_files.db` | 垃圾 / 本机状态 | — |

`verify-package.sh` 会复查一遍：发现 `.env`、`*state*.json`、`rclone.conf`、`.onnx/.bin/.mp4/.mp3`、
`.log`、`.pyc` 或 `sk-`/`AKIA` 明文即报错。

---

## 10. 迁移专属坑（从 P1–P17 里挑最会咬人的）

| 编号 | 症状 | 处理 |
|---|---|---|
| P1 | 纯音乐转出 **0 段** | VAD 把歌声当静音；用 `transcribe_song.py`（关 VAD + `condition_on_previous_text=False`） |
| P2 | `medium` + `language=zh` 输出**繁体 + 乱码** | 英文/混合内容别硬套 zh；课程类用 `transcribe_en.py` |
| P3 | LLM 后处理返回**空 content**、`finish_reason=length` | DeepSeek V4-Flash 是思考型，必须 `"thinking":{"type":"disabled"}` |
| P5 | 后台产物权限 **000** | 进程内 `os.umask(0o022)`；脚本已带，别再自己 `>` 重定向覆盖 |
| P6 | 换 venv 后 `libavformat` 缺失 | 一律 `/usr/bin/python3.11` + 系统 dist-packages |
| P7 | `nohup` 起的转写读不到 `HF_HOME` | 命令行显式 `HF_HOME=… OMP_NUM_THREADS=4` |
| P8 | 跨文件系统 `os.rename` 报 `Errno 18` | 产物先落本地盘再 mv |
| P15 | cron `script=` 传绝对路径被拒 | 只传 `~/.hermes/scripts/` 下的文件名 |
| — | 抖音合集只拿到 6 集 | 合集页滚动无效，用 `douyin_collection.py` 的接口枚举 |
| — | 抖音 30 天后 403 | `refresh_douyin_cookies.py` 续期 |

完整 17 条见 `docs/NAS转写系统说明.md` 第四章。

---

## 11. 完整性校验

```bash
sha256sum -c CHECKSUMS.sha256          # 逐文件比对
python3 -c "import json;print(len(json.load(open('manifest.json'))),'files')"
```

`manifest.json` 每条含：目标路径、**原始绝对路径**（对照旧机用）、字节数、sha256。
