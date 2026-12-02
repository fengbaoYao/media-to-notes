---
name: video
description: 统一视频工作流 — 抖音下载 + 转写 + AI 笔记整理 (macOS/NAS)
version: 3.7.0
platforms: [macos, linux, nas]
metadata:
  hermes:
    tags: [视频, 抖音, 下载, 转写, Whisper, 画质选择, 笔记整理]
prerequisites:
  python_packages: [faster-whisper, playwright, httpx]
  system_packages: [ffmpeg, ffprobe]
  environment_variables:
    - HF_HOME=/root/.hermes/whisper-models/models (NAS)
    - DOUYIN_STATE_FILE=/root/.hermes/video_download/douyin_state.json
    - CHROME_CDP_URL=http://127.0.0.1:9222 (NAS, 每次使用 video_pipeline.py 前必须设置；先用 start-chrome-cdp.sh 启动 Chrome)
  notes:
    - "NAS Python 仅用 /usr/bin/python3.11（系统 Python），venv 的 libavformat 缺失"
    - "Whisper 模型缓存路径已修复为绝对路径 /root/.hermes/whisper-models/models，不依赖 HERMES_DATA_ROOT"
    - "video_pipeline.py 的 sys.path 已修复为 __file__ 相对路径，不再依赖 HERMES_DATA_ROOT（2026-05-13）"
    - "笔记版本要求：默认生成两个版本（{标题}_笔记.md 语义分段 + {标题}_笔记V2.md 三段式）。用户如说'只转写一个笔记'则按需生成一个综合完整版，不要强行拆成两个。"
    - "NAS 使用 video_pipeline.py 前必须先启动 Chrome headless + CDP（见注意事项第22条）。如果使用 download_and_transcribe.py 应急脚本（推荐），不需要 Chrome CDP。"
---

# 统一视频工作流 Skill (v3.6)

## 触发条件

用户发送以下内容时激活：
- 抖音分享链接（如 `https://v.douyin.com/xxx`、`https://qishui.douyin.com/s/xxx`）
- 抖音分享文本（飞书/微信中链接被渲染为可点击链接，纯文本提取不包含 URL）
- "视频转写" / "/视频转写"
- "下载转写 <抖音链接>"
- "下载抖音"
- "帮我下载这个抖音视频"
- 飞书收到视频 + 用户发送"视频转写"

## 工作流

### 流程 A：抖音链接 → 下载 + 转写 + 笔记（完整；推荐）

```
用户发送抖音链接或分享文本
       ↓
[步骤 0] 提取 URL
   情况 A：用户发送了标准 v.douyin.com 或 www.douyin.com 链接 → 直接使用
   情况 B：用户发送了抖音分享文本（无可见 URL）→ **URL 不可提取**
     ⚠️ 飞书/微信渲染可点击链接后，纯文本提取不包含 URL。
     不要试图用浏览器搜索或 API 搜索找到视频（均触发 CAPTCHA）。
     直接回复用户：「飞书渲染了链接但文字提取中没有 URL，请直接发一下 v.douyin.com 格式的链接」
   情况 C：用户发送了 汽水音乐（qishui.douyin.com / music.douyin.com）链接
     ⚠️ 汽水音乐是抖音音乐平台，DouYinDownloader 不支持 music.douyin.com 域名。
     处理方法：
     1. 短链接解析后得到 music.douyin.com/qishui/share/ugc_video?ugc_video_id={id} 格式
     2. 提取 ugc_video_id 参数值
     3. 构造标准抖音 URL：https://www.douyin.com/video/{ugc_video_id}
     4. 用标准 URL 继续后续流程（--list-qualities、下载等都正常）
       ↓
[步骤 1] 解析短链接为完整 URL（参见 Playwright 超时陷阱 note）
   curl -sL -o /dev/null -w "%{url_effective}" "<链接>"
   → 得到完整 URL（可能是 www.douyin.com/video/{id} 或 music.douyin.com/...）
   
   如果结果是 music.douyin.com 域名 → 按情况 C 提取 ugc_video_id 并构造标准 URL
       ↓
[步骤 1] 获取画质选项
   /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py \
     --list-qualities <完整URL>
       ↓
[步骤 2] 展示画质选项 + 启动超时回退

   **关键规则：必须在回复中展示选项的同时，创建一个1分钟超时 cronjob 作为回退。**
   不能"先展示再干等"——飞书/微信等异步通道没有内置超时等待机制，干等会卡死。

   做法：
   1. 在回复中给出画质选项，写明"1分钟内回复选项序号，否则自动选最高画质"
   2. 同时调用 `cronjob action='create' schedule='1m' name='画质选择超时回退-{视频ID}'`
      - prompt 要包含完整 URL、视频标题、最高画质对应的 index/label
      - prompt 示例：`"抖音视频 {标题} 画质选择超时，自动选择最高画质（index 0 / 1080p）。执行下载+转写完整流程。使用video skill。"`
      - skills: ['video']（让超时后的自动流程也能用 skill 知识）
   3. 用户如果在1分钟内回复了选择，先 `cronjob action='list'` 找到该 cronjob，再 `cronjob action='remove' job_id='...'` 取消超时回退，然后按用户选择继续执行

   如果超时触发，cronjob 会自动执行下载+转写完整流程，不会卡住。
       ↓
[步骤 3] 选择转写模型（根据内容语言）
   ╔══════════════════════════════════════════════════════╗
   ║ 语言判断 → 推荐模型                                  ║
   ╠══════════════════════════════════════════════════════╣
   ║ 中文（纯中文讲演、教程） → medium（速度1x，质量够）    ║
   ║ 英文 / 英中混合          → large-v3（正确识别语言）   ║
   ║ 不确定 / 自动检测       → large-v3 + 去掉language参数 ║
   ╚══════════════════════════════════════════════════════╝
   ⚠️ 2026-05-13 实测：medium 强制 language='zh' 时，
      英文内容会输出繁体乱码。large-v3 即使设 language='zh'
      仍能正确识别英文。详见 references/model-selection-guide.md
       ↓
[步骤 4] 下载 + 转写
   ⚠️ 抖音标题常包含长描述，video_pipeline.py 直接用它做文件名会触发
      [Errno 36] File name too long。**优先使用应急脚本**（自带截断+CLI）：
   
   # 推荐：应急脚本 + CLI 参数（自动截断文件名，输出短目录名）
   OMP_NUM_THREADS=4 /usr/bin/python3.11 \
     /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py \
     --url <完整URL> --quality 0 --model large-v3 --lang zh
   
   # 备选：video_pipeline.py（仅当标题简短无风险时）
   /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py \
     <完整URL> --quality 1080p --model large-v3
   
   # 极简：通过编辑脚本配置变量（无需传参）
   OMP_NUM_THREADS=4 /usr/bin/python3.11 \
     /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py
       ↓
   转写输出到: 视频转写工作区/{视频名}/
   生成: _转写.json + _台词.md + _AI提示词.md
       ↓
[步骤 5] AI 整理笔记（Phase 2 — 见下方独立章节）
   a. 读取 AI提示词.md 获取完整转写内容
   b. 按用户要求生成笔记（默认两个版本；用户说"只转写一个笔记"则生成单一综合版）
   c. 复制笔记到 vault，推送到 Kodo
       ↓
通知用户完成
```

### 流程 B：已有视频 → 仅转写

```
用户发送"视频转写"
       ↓
调用 video_pipeline.py --transcribe-only <视频路径>
       ↓
生成 JSON + 台词.md + AI提示词.md
       ↓
Phase 2：AI 整理笔记 + 复制到 vault + 同步 Kodo
       ↓
通知用户
```

### 流程 C：仅下载（不转写）

```
用户发送"下载这个视频，不转写" / "仅下载视频"
       ↓
跳过画质交互（无回复即最高画质），直接后台/前台并行下载
       ↓
调用 douyin_download_only.py --url <完整URL>（推荐，见下）
       ↓
重命名去掉过长截断、补 .mp4 后缀 → ffprobe 验证 → 通知用户
```

### 流程 D：图文帖（图集）下载

用户发来 `v.douyin.com` 短链，解析后得到 `https://www.douyin.com/note/<id>`（图文帖）。

⚠️ **`/note/` URL 拿不到数据**：PC 网页对 note 页做 SSR，不触发 `aweme/v1/web/aweme/detail` 接口，直接调会报 `AwemeNotFoundError: Could not capture aweme/detail API`（换 headless/CDP 都一样）。**把 URL 换成 `https://www.douyin.com/video/<同一个id>` 即可正常触发接口**（同一条内容，视频/图文共用 aweme_id）。

推荐脚本：`/root/.hermes/workflows/douyin_download_images.py`

```bash
python3.11 /root/.hermes/workflows/douyin_download_images.py \
  "https://www.douyin.com/video/<id>" "/root/.hermes/downloads/<短名>"
```

- 解析 `aweme_detail.images[]`，逐张下载
- **两套 URL 的区别（实测 2026-09-18）**：
  | 字段 | 内容 | 结论 |
  |---|---|---|
  | `url_list[0]` (`~tplv-dy-aweme-images:q75.webp`) | **无水印**原图 | ✅ 首选 |
  | `download_url_list[0]` (`~tplv-dy-water-v2:...`) | 底部居中带作者抖音号水印 | 备选/署名用 |
  两套分辨率**相同**（实测均 1352×2048，像素差仅在底部水印区域 y≈1951-2005）
- **签名 URL 不能改模板**：只改 `~tplv-...` 后缀（如换 `:origin`/`:q100`/去掉 tplv）一律 403，签名覆盖了完整路径。想要别的画质只能换另一条 url_list 条目
- 图片是 **webp**，落盘务必用 `.webp` 后缀（不要写 `.jpg`，否则部分查看器/工具报错）
- 输出：根目录 `01.webp...` 无水印版，子目录 `带水印版/` 带水印版
- 归位目录（与 `抖音视频/` 平级，2026-09-18 建立）：

```
/home/your-user/抖音图片/<YYYY-MM-DD>_<作者>_<短标题>/
```

```bash
BASE="/home/your-user/抖音图片"; mkdir -p "$BASE" && chmod 755 "$BASE"
python3.11 -c "import shutil; shutil.move('/root/.hermes/downloads/<短名>', '$BASE/<目录名>')"
# 之后递归 chmod 755 目录 / 644 文件
```

**推荐脚本**：`/root/.hermes/workflows/douyin_download_only.py`（2026-09-16 新增，纯下载无转写）

```bash
cd /root && python3.11 /root/.hermes/workflows/douyin_download_only.py \
  --url "https://www.douyin.com/video/<id>"
```

- 走 DouYinDownloader Python API，**不需要 Chrome CDP**（避开 CDP API 拦截失败问题）
- 默认 `--quality 0`（最高画质），逐条打印所有画质选项
- 输出到 `/root/.hermes/downloads/`，自动 chmod 644
- ⚠️ `sanitize_filename` 会按字节预算截断长标题，**可能把 `.mp4` 后缀和画质标签一起截掉**（实测文件名以 `..._视频-adapt_low` 结尾、无扩展名）。下载后务必用 `mv` 改成短名 + `.mp4` 后缀，例如：
  ```bash
  mv -- "<截断长名>" "2026-01-31_RacketBrothers_3.0网球日常_背面视角拉个球_2160p.mp4"
  ```
- 完成后用 `ffprobe -v error -show_entries stream=codec_name,width,height -show_entries format=duration,size -of default=nw=1 <文件>` 验证可播放再回复用户

**下载后归位（用户会说「移到我的个人文件夹」）**：`/root/.hermes/downloads/` 是 Hermes 内部目录，**用户在 NAS 文件 App 里看不到**，所以抖音个人收藏视频要搬出去。约定落点（2026-09-16 用户确认）：

```
/home/your-user/抖音视频/
```

```bash
DST="/home/your-user/抖音视频"
mkdir -p "$DST" && chmod 755 "$DST"   # NAS ACL 坑：不 chmod 会变 mode 000
mv -- "/root/.hermes/downloads/<文件>" "$DST/" && chmod 644 "$DST/<文件>"
```

- NAS 上没有叫「个人文件夹」的 share；用户说「我的个人文件夹」= `/home/your-user/`（UGOS 个人文件夹 = 用户 home）。往里放内容时**默认候选是 `抖音视频/`**，别直接往 home 根目录丢散文件（home 根会被迅雷任务目录占满）
- 该目录在 home 根而非 `下载/`，`media_ingest.py` 只扫 `下载/`，所以不会被入库脚本碰（网球黑名单之外的抖音视频也安全）
- 跨设备（`/root` 与 `/home` 不同文件系统）用 `mv` 即可；Python 里必须用 `shutil.move`，`os.rename` 会报 `Errno 18`

### 流程 E：抖音合集（collection / series）批量下载

触发：用户发来「合集里的某一集」并问「能不能下载整个合集 / 批量下载」。

**结论：可以，已跑通（2026-10-12，实测合集「深度学习」35 集）。** 脚本：`scripts/douyin_collection.py`

关键技术点（都是实测踩出来的）：

1. 合集在抖音内部叫 **series**：视频详情的 `aweme_detail.mix_info.mix_id` 就是 `series_id`；
   `mix_info.statis.updated_to_episode` 是官方总集数（本篇 35）。
2. **合集页不会翻页**：`https://www.douyin.com/collection/{mix_id}` 永远只请求 `cursor=0&count=6`，
   DOM 里也只有 6 集（预览），滚动/点按钮全部无效；`/mix/{id}` → 404，`iesdouyin.com/share/mix/{id}` → 204。
3. 真正的列表接口：`/aweme/v1/web/series/aweme/?series_id=<mix_id>&cursor=<n>&count=<n>`
   - 页内裸 `fetch`（无签名）→ `status_code=5`，被拒
   - **正确姿势**：在页面上下文用 `window.byted_acrawler.frontierSign({url})` 取签名参数，
     拼回 URL 后 `fetch(url, {credentials:'include'})` → 可自由翻页（`count=20`，`cursor=max_cursor`，`has_more` 判结束）
   - `window.byted_acrawler` 的键：`frontierSign / init / getReferer / setTTWid / …`（用于探测签名 SDK 是否可用）
4. 响应里 `aweme_list[*].video.bit_rate[*].play_addr` **自带播放地址**（含 1440p/2008p 档），
   **不必逐集打开视频页**；直接 `video_download.downloader.download_file(url, path)`（Referer: douyin.com）即可下。

```bash
# 列全集
python3.11 /root/.hermes/skills/hermes/video/scripts/douyin_collection.py --list "<任一集URL>"
# 下载全集（最高画质；落在 --out/<合集名>/，文件名 NN_标题_高度p.mp4，已存在的会跳过）
python3.11 /root/.hermes/skills/hermes/video/scripts/douyin_collection.py \
  --download "<任一集URL>" --out "/home/your-user/抖音视频"
# 范围 / 画质上限
... --download "<URL>" --out DIR --from 1 --to 10 --max-height 1080
```

实测数据：「深度学习」合集 35 集、合计 1.75GB、15.3 小时；两页（20+15）拿全，
ep01/ep02 下载 + ffprobe 校验通过（hevc 2782x1440 / 2860x1440）。NAS 上用系统 `python3.11`，
`DOUYIN_STATE_FILE` 默认 `/root/.hermes/video_download/douyin_state.json`。

### 流程 J：汽水音乐「单曲」链接（track_id，2026-12-01 实测，非视频）

触发：`https://qishui.douyin.com/s/xxxx/` 短链解析后是
`https://music.douyin.com/qishui/share/track?track_id=<数字>&sec_sharer_id=...`（**没有 ugc_video_id**，不是视频帖，别去找 aweme_id）。

```bash
# 1) 解析短链拿 track 页
curl -sL -o /dev/null -w "%{url_effective}\n" "https://qishui.douyin.com/s/xxxx/"
# 2) 拉 SSR 页（桌面 UA），音轨直链就藏在 HTML 里
curl -sL -A "<桌面 Chrome UA>" -o /tmp/qs.html "https://music.douyin.com/qishui/share/track?track_id=..."
```

- 音轨直链：在 HTML 里 grep `douyinvod`，得到的 URL 带 `mime_type=audio_mp4`（AAC 129kbps 左右）；
  页面里 `\u002F` 转义要 `.encode().decode('unicode_escape')` 还原。
- 下载：`curl -L -A "<UA>" -e "https://music.douyin.com/" -o x.m4a "<直链>"`（不带 Referer 可能 403）。
- **官方歌词也直接躺在 SSR 里**：`<div class="ssr-lyric">…</div>` 按序取、去重（重复出现两遍），
  就是完整歌词（前两行常是「作曲：/作词：」）。**优先用它，比 Whisper 准得多**（成品音轨有伴奏，Whisper 同音字错误多）。
- 按需转 MP3：`ffmpeg -i x.m4a -c:a libmp3lame -b:a 192k "标题.mp3"`。

**歌曲转写（关键坑）**：`transcribe_nas.py` 里 `vad_filter=True` 是硬编码的，**整首歌会被 VAD 判成非人声 → 只出 1 段，内容还是幻觉句**
（实测输出「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」，18.6s 就“跑完”）。看到这种结果不要当成功。
改成 `vad_filter=False` + `condition_on_previous_text=False` + `language='zh'` + `initial_prompt` 给首句歌词（脚本示例见
`/root/.hermes/downloads/qishui/transcribe_song.py`）。139s 的歌 large-v3/beam5 约 250s（4 线程）。
即便如此副歌循环处仍会重复同一句若干次，交付时如实标注、不要自行改写。

### 流程 K：某个作者的「全部作品」批量下载（不是合集时用）

触发：「下载这个用户的所有视频」。⚠️ 先跑 `douyin_collection.py --list` 验证：
很多「第N集」连载其实是**作者手动编号**，没有 mix_info（实测 2026-10-23「刘海儿在风中飘荡」→ 直接报「不属于任何合集」），
这时要用**作者作品列表接口**，不是 series 接口。

脚本：`scripts/douyin_user_posts.py`（2026-10-23 新增）

```bash
# 列作者全部作品（含时长/分辨率/体积）
python3.11 scripts/douyin_user_posts.py --list "<任一作品URL>"
# 下载全部（最高画质；落在 --out/<作者名>/，文件名 NNN_标题_<高>p.mp4）
python3.11 scripts/douyin_user_posts.py --download "<URL>" --out "/home/your-user/抖音视频"
```

技术点：
1. 作者 `sec_uid` 从作品页 `aweme/detail` 的 `author.sec_uid` 取；
2. 作品列表接口 `/aweme/v1/web/aweme/post/?sec_user_id=<sec_uid>&max_cursor=<n>&count=20`，
   同样必须在页面上下文用 `window.byted_acrawler.frontierSign({url})` 签名后 `fetch(credentials:'include')`，
   裸 fetch → `status_code=5`；
3. 按 `create_time` **升序**编号（连载顺序 = 发布顺序），`aweme_list[*].video.bit_rate[*].play_addr` 直接可下；
4. 抖音标题里带 `#话题` → 用 `desc.split('#')[0]` 再截 50 字，否则文件名超长。

### 流程 F：多集批量转写 + 模型纠错（逐字稿出稿）

触发：用户给一个合集/多集目录，要求「全部跑转写」「按顺序写好转写文档」「保留原文」「通过模型纠正转写问题」。

**1) 批量转写**：`scripts/transcribe_batch.sh <视频目录> <输出根目录> [模型] [分片 k/n]`
- 按文件名排序处理（`NN_xxx.mp4` → 课程顺序）、已完成（存在 `_转写.json`）自动跳过 → 可断点续跑；
  进度写 `<输出根>/_progress.log`，每集细节写 `<输出根>/<集名>/_transcribe.log`
- **提速（2026-10-12 NAS Intel 8505 实测）**：`WHISPER_BEAM=1 WHISPER_BEST_OF=1 WHISPER_COND_PREV=0`
  → 单进程 4 线程 **1.79x 实时**（默认 beam=5 只有 0.92x，慢一倍）；**2 路分片各 2 线程 → 合计 2.09x**（最优）
- `transcribe_nas.py` 已支持 `WHISPER_BEAM / WHISPER_BEST_OF / WHISPER_COND_PREV / OMP_NUM_THREADS(cpu_threads)`，
  默认值保持历史行为（beam=5）不受影响

**2) LLM 纠错**（只纠错、保留原文、不总结）：`scripts/correct_transcripts.py --transcript-dir <工作区> --out <输出目录> --episodes <episodes.json>`
- key 从 `/root/.hermes/.env` 读 `DEEPSEEK_API_KEY`（`DEEPSEEK_BASE_URL` 可选），默认模型 `deepseek-v4-flash`
- ⚠️ **`deepseek-v4-flash` 是思考型模型，必须传 `"thinking": {"type": "disabled"}`**（脚本已默认关掉，`CORRECT_THINKING=1` 可开）：
  不关思考时 reasoning token 会把 `max_tokens` 吃光 → 返回 `content=""` + `finish_reason=length`，35 集里大批分片全失败。
  关掉后实测同一集 **168s → 8s**（快 20 倍），token 减半，质量不变。
- 并发：`CORRECT_CONCURRENCY=3`（默认），分片用线程池并行、`pool.map` 保序；分片预算 `CORRECT_CHUNK_CHARS=2500` / `CORRECT_MAX_LINES=60`
- prompt 只允许：修同音字/术语/英文大小写/标点、合并碎句；**禁止删减/增补/总结**；听不清标 `[听不清]`
- JSON 模式返回 `{"lines":[...]}`；解析失败→拆半递归重试（小到 6 行停止）→仍失败保留原文；
  **传参必须是 `s['text']`**（首跑曾把 segment dict 直接拼进 payload，产出 dict repr 混进结果后崩在 `''.join`）
- 输出 `NN_标题.md`（H1 标题截 60 字 + 元信息 + 每约 2 分钟一段带 `[mm:ss]` 的段落）+ `00_课程目录.md` 索引；已存在即跳过 → 可反复跑
- **集号前缀兼容 2 位与 3 位**（2026-10-23 修）：原先正则只认 `^\d{2}_`，遇到作者作品批量下载的 `001_xxx/` 目录会「待纠错 0 篇」静默跳空。
  现已放宽到 `^\d{2,3}_`（索引文件名/标题解析同步用 `re.match(r'^(\d+)_')`）。若运行后显示 0 篇但 `_转写.json` 确实存在，先查目录名位数。

实测（2026-10-12 深度学习合集 35 集 / 15.3h / 约 2.4 万段）：转写 ~7.2h（2 路并行）+ 纠错 **6 分钟**，
产出 35 篇共 **32.3 万字**，术语修正效果显著（例：第 01 集「排套式」9 处 → 0，PyTorch 1 → 23 处）。

**3) 可读笔记版（用户嫌逐字稿「没标点、没段落」时用）**：`scripts/notes_from_transcripts.py --src-dir <逐字稿目录> --out <新笔记目录> --episodes <episodes.json>`
- 两遍生成：① **全篇一次性**输入 → 概览（主题 / 带时间点的分节大纲 / 核心概念 / 要点）；② 按 ~6000 字分块重写 → 补标点、语义分段、`###` 小标题，**保留全部信息（非摘要）**，段首保留 `[mm:ss]`
- 输出到**独立文件夹**（不动逐字稿版、不动原转写），每篇 = H1 + 元信息 + `## 内容概览` + `## 正文`；并生成 `00_课程目录.md`
- 并发 `NOTES_CONCURRENCY=3`；`deepseek-v4-flash` 同样要 `thinking=disabled`
- 实测 35 集：约 12 分钟生成 40.9 万字（比逐字稿 +27%，增量全是标点/分段/小标题）

**4) 模型整理版（带图、按原讲解顺序重整）**：`scripts/extract_slides.py`（抽帧）+ `scripts/notes_model_version.py`（重写）
- 触发：用户要「模型整理版 / 知识点别遗漏 / 多放图片（优先原视频截图）/ 不要破坏原讲解顺序」
- 抽帧：`extract_slides.py --video <视频> --out-dir <图目录> --prefix 05 --scene 0.14 --min-gap 8 --max-frames 34 --sheet <联系表.jpg>`
  - 场景切换 + 灰度差去重 + 去纯色帧；输出 `<prefix>_<mmss>.jpg` + `frames_index.json` + 带序号/时间的联系表
  - **教学视频建议 scene 0.12~0.15**（0.30 只出 10 张，动画式翻页抓不全）；联系表可用 vision 核对每张画面内容
- 重写：`notes_model_version.py --transcript <逐字稿md> --frames-dir <图目录> [--captions idx→画面描述.json] --out <新目录> --meta meta.json [--web-images web.json]`
  - ① 规划：全文 + 帧清单 → 分节计划（顺序＝原视频顺序、每节配 1-3 张图、知识点清单）+ 术语表
  - ② 分节重写：逐字稿按 `[mm:ss]` 半开区间切片 + 该节配图 → 正文；**模型补充内容必须用 `> **扩展**：` 标出**
  - ③ 拼装：H1 + 元信息 + 讲解导览 + 分节 + 延伸图示 + 名词速查；图片复制进 `<out>/attachments/`
- 坑（都已修）：
  - 切片必须**半开区间 [a,b)**，否则相邻小节重复同一段内容
  - 模型每节都从「图1」重新编号 → 拼装后统一重排为全文连续编号
  - `--captions`（帧号→画面描述）显著提升图注准确度；没有它则由模型按时间点从逐字稿推断
  - 网络图片优先 Wikimedia Commons（CC 授权、可商用、要署名）：**用 curl + 浏览器 UA** 下载（urllib 会被 403）；SVG 可用 Playwright 截图转 PNG
- 实测（2026-10-12 第 05 集 反向传播，35 分钟）: 15 张幻灯片 + 1 张网络图，12 节 2 万字，约 30 秒生成
- **⚠️ 抽帧算法升级（2026-10-13）**：`extract_slides.py` 用的是**场景切换**检测，切换点那帧常是过渡动画/转场中途 → **字糊看不清**（用户明确反馈）。
  改用 **静止段(plateau)检测 + 静止性自证**：4fps 灰度采样 → 逐帧 `diff<1.2 且持续≥1.2s` 为 plateau → 取 `plateau_start+0.8s` 那帧（不取切换点）→ 自证 `t` 与 `t+0.5s` 差 `<1.2` → 过拉普拉斯方差(≥80)+中央梯度像素占比(≥0.02)门槛 → 话题边界每节留 1–2 张。糊了要在同 plateau 内换时间点重截，不是丢掉知识点。
- **本地 agent 接手模式（省钱）**：模型整理版这类「抽帧+长文重写」在 NAS 上跑烧 token，可切到 Mac 上的 coding agent（Codex/Claude Code/OpenCode）。
  做法：在视频目录下建 `_Mac交接/`，放 `TASK.md`（全相对路径的 prompt）+ `00_交接说明.md`（人看的接手流程）+ `transcripts/` + `sample/` + `episodes.json` + `prepare.sh`/`run.sh`，
  视频留在上一层（TASK 按 `.` → `./videos` → `..` 找），输出到 `out/`；`prepare.sh` 自检+建 venv，`run.sh` 拼 TASK+范围说明喂给 agent。`TASK.md` 与 agent 无关，Codex/Claude/OpenCode 都能接。
  - 坑：视频后缀不统一（深度学习集 **33–35 集是 2008p/2004p**，按 `_1440p` glob 只剩 32 集）→ 一律 `NN_*.mp4`
  - 坑：各集宽高比不同（2782×1440、3608×2004…），缩放后帧高不同 → **别硬编码帧字节数**（256×144=36864 会错位），按实测算
  - 坑：`git init` 只能在交接目录里做，别在放视频的上层目录（1.8G mp4 会被纳入版本控制）
  - 实例（2026-10-13）：`/home/your-user/抖音视频/深度学习/_Mac交接/`（tar 包在 `/root/.hermes/tmp/dl_交接最终版.tar.gz`）

**4.5) 笔记质量标准（做/审笔记时逐条对照 `learning-notes` 技能）**：逐字稿决定讲解顺序、视频截图只用于核对页面与时间（正文/图注/文件名时间码三者必须吻合）；三层内容分开——① 视频讲述 ② 外部资料校正 ③ 初学者补充，视频讲错要温和纠正并给来源；先直觉与动机再术语/符号/公式/张量形状/例子/适用边界；**图片数量服从内容质量、不设单集上限、不为凑数加重复或模糊图**；删重复帧要同步改图注编号与索引；交付时说明改了哪些集、跑了哪些检查、哪些待人工确认（自动检查通过只证明其检查范围）。
- ⚠️ 时间码只能从**核验过的索引/文件名**读，别把秒数小数直接当 `MM:SS` 写（会出 `00:67` 这类非法时间）
- ⚠️ **LaTeX 反斜杠被转义成 `\t`/`\b` 控制字符**是批量生成笔记的高发坑 → 交付前 `grep -P '[\x00-\x08\x0b\x0c\x0e-\x1f]'` 扫一遍

**5) 长任务韧性**（十几小时的任务必须这么干）：把「转写 → 纠错 → 索引 → Kodo 同步」串成一个 pipeline 脚本放后台跑，
再建 **30 分钟 cron 看门狗**（`no_agent=true` + 脚本，空 stdout 即静默）：进程死了自动 `setsid nohup` 重启、全部完成时只通知一次。
实例（2026-10-12 深度学习合集 35 集 / 15.3 小时音频）：`/root/.hermes/tmp/dl_collection/pipeline.sh` + `/root/.hermes/scripts/dl_watchdog.sh`。

### 流程 I：X / Twitter 视频（yt-dlp 不用装，走 syndication API）

触发：`https://x.com/<user>/status/<id>/video/1` 这类链接。

1. **拿直链（无需登录、无需 yt-dlp）**：
   ```bash
   export https_proxy=http://127.0.0.1:7890 http_proxy=$https_proxy   # 境外 TLS 常重置，必须走 mihomo
   curl -s "https://cdn.syndication.twimg.com/tweet-result?id=<TWEET_ID>&token=a" -H "User-Agent: Mozilla/5.0"
   ```
   返回 JSON 里有 `text`（推文正文，可做标题参考）、`mediaDetails[0].video_info.variants[]`（含 `content_type` / `bit_rate` / `url`）。
   - 选 `video/mp4` 里 bit_rate 最高的一档（`m3u8` 不要直接下）。实测 2h 视频 720p 档只有 414MB（bit_rate 字段是「档位标称」，实际码率低得多，别按它估体积）
   - 若 1080p 档下载过慢（代理 ~1MB/s），720p 已足够做笔记/看幻灯片文字
2. **下载 + 校验**：`curl -L --retry 5 -C - -o xxx.mp4 <url>`（`-C -` 支持断点续传，长视频必须加），再 `ffprobe -show_entries format=duration,size` 核对时长与推文 `durationMs` 是否一致。
3. **识别讲者/出处**：X 转发版常被剪辑且无片头。用抽帧（`ffmpeg -ss <t> -frames:v 1`）+ vision 看画面，再用 YouTube 搜索页 + watch 页 `lengthSeconds/uploadDate/ownerChannelName` 核对原始视频（本次实例：推文称「Karpathy 讲座」→ 实为《How I use LLMs》，YouTube 2:11:12 upload 2025-02-27，X 版 2:03:47 是剪辑转发）。**别直接照抄推文案里的讲者/标题。**
4. **长视频分片转写（2h 级必用）**：
   ```bash
   bash scripts/x_video_shard_run.sh <video.mp4> <out_dir> 3   # 3 片 × 2 线程，nohup 交错启动
   python3.11 scripts/x_video_merge.py <video.mp4> <out_dir> 3  # 合并 → _转写.json/_台词.md/_AI提示词.md
   ```
   - 单条脚本：`x_video_shard.py <video> <out_json> <idx> <start> <end> <threads>`
   - ⚠️ **`clip_timestamps` 返回的时间戳是绝对时间**，不要再加 offset（加了会整体错位，实测确认）
   - ⚠️ `clip_timestamps` 会让 `vad_filter` **失效**（库的限制），安静段落仍会走模型
   - ⚠️ **3 片同跑的模型加载峰值会吃满 16GB 内存**（本次出现 swap 8.9GB + 一次 worker 被杀）→ `x_video_shard_run.sh` 里各片**间隔 75s 交错启动**；RSS 稳定后约 2–2.5GB/片
   - 实测：2h03 视频 large-v3/int8/beam=1，3 片并行各 ~67 分钟完成（≈1.8x 实时）；单进程 5 线程则是 0.78 rtf（≈96 分钟）——分片只省 30 分钟，CPU 是硬上限
   - 中文内容可换 `distil-large-v3`（缓存里若无该 repo 需先下），英文/中文都建议 `X_LANG=en|zh` 显式指定
5. **中文笔记（英文讲座 → 中文两版）**：
   ```bash
   python3.11 scripts/x_notes_zh.py --transcript-json <..._转写.json> --out <notes_dir> \
     --meta meta.json --title "讲者：主题（原名）" [--chunk-chars 4000] [--concurrency 3]
   ```
   - 三遍：① 全篇概览（title_zh / 30 节左右 outline / concepts / takeaways）② 分块「翻译 + 补标点 + 保留全部信息」→ `_v1_parts` ③ 分块「细节实录」→ `_v2_parts`，最后拼 `_笔记.md` + `_笔记V2.md`
   - 断点续跑：`_v1_parts/`、`_v2_parts/`、`_overview.json` 存在即跳过；改标题重跑只要几秒
   - `meta.json`（source/speaker/duration）能覆盖掉模型瞎猜的「讲者自述」行
   - 实测 142K 字符英文逐字稿 → V1 5.8 万字 / V2 6.9 万字，约 4 分钟（并发 3、deepseek-v4-flash、thinking disabled）

### 流程 H：小红书（RED）视频 —— 必须先有登录态（2026-10-23 实测）

结论：**能下，但登录态是硬门槛**，游客态连"有没有这条笔记"都读不到。

实测（NAS，headless Chromium，无任何 cookie）：

| 探测 | 结果 |
|---|---|
| PC UA 打开 `/collection/item/<id>` | 页面空白、0 条笔记，拿不到 note id |
| PC UA 打开 `/explore` | 只渲染登录弹窗（扫码/手机号），feed 0 条 |
| 移动端 UA | 直接「安全验证 · 拖动箭头完成拼图」滑块 |
| 游客 `web_session` 调 `/api/sns/web/v2/user/me` | `{"code":-1,"success":false}` |
| 首屏偶发纯白 | 新建 context 重试即可（第 2 次通常正常） |

**可靠的登录判定**（别再用 cookie 猜）：页面里
`window.__INITIAL_STATE__.user.loggedIn === true` 且 `userInfo.guest !== true`。
⚠️ 踩过的坑：① 小红书给**游客也发 `web_session`**，用"cookie 是否变化"判断会假阳性（合集笔记 0 条却报成功）；
② 游客态 `/explore` 偶尔也渲染出少量推荐 `/explore/<id>`，所以**不能用 /explore 的 id 数量判定**，要用目标**合集页**+`loggedIn`。

登录后取流：`note.noteDetailMap[id].note.video.media.stream.{h264,h265,av1}[0].masterUrl`
（或 `video.consumer.originVideoKey` → `https://sns-video-bd.xhscdn.com/<key>`），curl 带 `-e https://www.xiaohongshu.com/` 即可。

脚本：`scripts/xhs_download.py`（单篇 / 合集列举 / 合集批量下载 / `--probe` 试下 1MB），state 走 `/root/.hermes/xhs_state.json`。

扫码登录实操坑：网页端二维码**约 3 分钟失效**，且每次刷新页面就换码 —— 给用户扫码时把进程里的 `QR_TTL` 调到 600~900 秒并**别再刷**，否则用户扫到的永远是被换掉的那张。
更稳的做法：让用户在 Mac（已登录）上导出 cookies，或从浏览器任意请求里复制 `Cookie:` 头，直接写 state。

转写完成后，必须执行以下步骤整理笔记，这是整个工作流的最终产出：

### 1. 读取转写内容

```python
# 读取 AI提示词.md 文件（含完整转写文本 + 整理指令）
content = read_file("{输出目录}/{视频名}_AI提示词.md")
# 或直接读取 _转写.json 获取结构化数据
```

### 2. 生成笔记版本

**默认两个版本**，但 **用户可能明确要求只生成一个版本**（如说"只转写一个笔记"），此时按用户要求执行，生成一个综合性的完整笔记（结合语义分段 + 精炼核心内容）。

#### 版本 1：`{标题}_笔记.md` — 语义分段 + 学习建议

按视频内容的结构分章节，保留所有观点和细节，格式：
```
# {标题}

> 视频时长：{时长}

## 一、章节标题
[完整的段落内容，不要省略任何细节]

## 二、章节标题
[完整的段落内容]

...（继续按语义分段）

## 附录：核心概念图谱/对比表
[根据视频内容添加]

## 学习建议
[实用性建议]
```

#### 版本 2：`{标题}_笔记V2.md` — 三段式结构

```
# {标题}

> 视频时长：{时长}

## 纯净精炼版
[最简洁的核心内容，只说做了什么、核心方法、一句话结论]

## 原视频细节实录
[完整保留视频的所有细节、观点、步骤、例子，按时间或逻辑顺序排列]

## 核心思想 & 亮点总结
[提炼视频最核心的洞见、金句、方法论总结]
```

### 3. 复制到 Obsidian Vault

**两个版本（默认）：**
```bash
cp "{工作区}/{视频名}/{标题}_笔记.md" \
   "{VAULT_DIR}/视频/{标题}.md"
cp "{工作区}/{视频名}/{标题}_笔记V2.md" \
   "{VAULT_DIR}/视频/{标题}_V2.md"
```

**单版本（用户要求"只转写一个笔记"时）：**
```bash
cp "{工作区}/{视频名}/{标题}_笔记.md" \
   "{VAULT_DIR}/视频/{标题}.md"
```

其中：
- VAULT_DIR = `/home/your-user/笔记/Ai和我的学习笔记`
- 文件夹名和笔记文件名都用笔记 H1 标题（例如 `# Agent Skills 实战` → `Agent Skills 实战.md`）

**⚠️ 复制后必须修复权限**：后台进程产生的文件权限为 0000，cp 后目标文件也继承 0000。修复：
```bash
chmod 644 "{VAULT_DIR}/视频/{标题}.md" "{VAULT_DIR}/视频/{标题}_V2.md"
```

### 4. 同步到 Kodo

```bash
/usr/local/bin/sync-notes.sh
```

或通过关键词"同步笔记"触发。

**⚠️ Kodo 同步可能跳过新文件**：`sync-notes.sh` 使用 `/tmp/video_synced.txt` 追踪已推送文件，如果追踪文件尚未更新，新文件可能被跳过。验证方法：
```bash
rclone ls qiniu:nas-transcripts/Ai和我的学习笔记/视频/ | grep "<标题关键词>"
```
如果缺失，手动推送并更新追踪文件：
```bash
rclone copy "{VAULT_DIR}/视频/{标题}.md" "qiniu:nas-transcripts/Ai和我的学习笔记/视频/"
rclone copy "{VAULT_DIR}/视频/{标题}_V2.md" "qiniu:nas-transcripts/Ai和我的学习笔记/视频/"
echo "{VAULT_DIR}/视频/{标题}.md" >> /tmp/video_synced.txt
echo "{VAULT_DIR}/视频/{标题}_V2.md" >> /tmp/video_synced.txt
sort -u /tmp/video_synced.txt -o /tmp/video_synced.txt
```

### 5. 笔记展示注意事项

**⚠️ 飞书 / Feishu 平台限制**：飞书渲染复杂表格效果很差（列不对齐、文本折叠）。如果需要展示对比性的结构化数据（如模型对比表、参数对比、版本差异等），**不要直接写在回复里**。改为：

1. 将内容写成 Markdown 笔记，放入 `01-收件箱/` 目录
2. 同步到 Kodo
3. 回复中简短说明内容要点，告诉用户"已放到收件箱，同步后打开看"

```
❌ 不要在飞书回复中放这个：
| A | B | C |
|---|---|---|
| x | y | z |

✅ 改成这样：
"对比结果我写了个笔记放收件箱了，同步后打开看。
几个要点：① medium 对中文好但英文会乱码
② large-v3 可正确处理英文
③ 速度差距约 30% 左右"
```

## 画质选择流程

### 标准交互流程

```
Step 1: 获取画质选项
  /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py --list-qualities <完整URL>
  
  返回 JSON 包含 title, author, duration, options[{index, label, width, height, size_mb}]

Step 2: 用 clarify 工具展示（最多4个选项）
  📺 {title}（{duration}）
  👤 {author}
  请选择画质：
    [1] 1080p (1920x1080) — XX.X MB
    [2] 720p (1280x720) — XX.X MB
    [3] 540p (960x540) — XX.X MB
    [4] 自动选择最高画质

Step 3: 下载+转写
  /usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py --select-quality <链接> <index>
```

### 备选：跳过交互直接指定画质

当 `--list-qualities` 不可用时（如 Playwright 异常），直接用 `--quality`：

```bash
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <完整URL> --quality 1080p
```

### 超时回退

如果启动后 1 分钟用户无回复（适用于飞书/微信等异步通道）：
- 创建1分钟 cronjob 作为超时回退（见步骤2的完整流程）
- 用户提前回复则取消 cronjob
- 如果 Playwright 连续失败导致 `--list-qualities` 不可用：直接 `--quality 1080p` 跳过交互

### 直接下载（绕过 video_pipeline.py）

当 `video_pipeline.py` 不可用时（文件名过长、CDP 失败等），使用 CL I 脚本：

```bash
OMP_NUM_THREADS=4 /usr/bin/python3.11 \
  /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py \
  --url <完整URL> --quality 0 --model large-v3 --lang zh
```

该脚本自带 `info.title[:50]` 截断（不会超限），使用 Python API 直接下载（不依赖 CDP），输出目录为 `{视频ID}_{画质标签}` 短名称。

## 关键路径

### macOS

| 用途 | 路径 |
|-----|------|
| Python 解释器 | `/opt/homebrew/bin/python3` |
| 统一工作流脚本 | `~/.hermes/workflows/video_pipeline.py` |
| 视频下载目录 | `~/Downloads/` |
| 笔记输出目录 | `~/Library/Mobile Documents/iCloud~md~obsidian/Documents/Ai和我的学习笔记/视频/` |
| 抖音登录态 | `~/.hermes/video_download/douyin_state.json` |

### NAS

| 用途 | 路径 |
|-----|------|
| Python 解释器 | **`/usr/bin/python3.11`**（系统 Python。**严禁用 venv**，libavformat 缺失） |
| 统一工作流脚本 | `/root/.hermes/workflows/video_pipeline.py` |
| 应急下载脚本 | `/root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py` |
| 下载保存目录 | `/root/.hermes/downloads/`（但 DATA_ROOT 可能指向用户笔记目录，此时在 `/home/your-user/笔记/downloads/`） |
| 转写输出目录 | `/home/your-user/笔记/视频转写工作区/{视频名}/` |
| Whisper 模型缓存 | `/root/.hermes/whisper-models/models/` |
| 转写脚本 | `/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py`（2026-05-15 修复：原路径不存在，已重新创建） |
| 抖音登录态 | `/root/.hermes/video_download/douyin_state.json` |
| 复制到 vault | `/usr/local/bin/copy_note_to_vault.sh` |
| 同步到 Kodo | `/usr/local/bin/sync-notes.sh` |
| 启动 Chrome CDP | `/root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh`（2026-05-15 新增，一键启动/停止/检查状态） |

## 使用方法

### 完整工作流（推荐）

```bash
# 交互式画质选择（两步法）
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py --list-qualities <完整URL>
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py --select-quality <完整URL> <索引>

# 直接下载+转写（自动最高画质）
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <链接>

# 指定画质（推荐：跳过 --list-qualities 的浏览器超时风险）
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <链接> --quality 1080p
```

### 子命令

```bash
# 仅下载
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <链接> --no-transcribe

# 仅转写已有视频
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py --transcribe-only <视频路径>

# 选择画质 + 仅下载
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py --select-quality <链接> <索引> --no-transcribe
```

### 转写参数

```bash
# 指定转写模型
/usr/bin/python3.11 /root/.hermes/workflows/video_pipeline.py <链接> --model large-v3
# 可选: large-v3, medium(默认), small, base, tiny

# 指定语言（建议：中文用 zh，英文留空让 auto 检测）
# medium + language='zh' + 英文音频 = ❌ 繁体乱码
# large-v3 + language='zh' + 英文音频 = ✅ 仍正确输出英文
```

### 独立下载+转写脚本（应急通道）

当 `video_pipeline.py` 因文件名过长、CDP 失败或其他环境问题时，使用 skill 自带的应急脚本：

```bash
# CLI 传参方式（推荐 — 无需编辑文件）
OMP_NUM_THREADS=4 /usr/bin/python3.11 \
  /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py \
  --url <完整抖音URL> --quality 0 --model large-v3 --lang zh

# 编辑配置变量方式（极简 — 无需记参数）
OMP_NUM_THREADS=4 /usr/bin/python3.11 \
  /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py
# → 编辑脚本顶部的 FULL_URL / QUALITY_INDEX / WHISPER_MODEL / WHISPER_LANG
```

> 该脚本包含 `os.umask(0o022)` 修复（不会产生 0000 权限文件）。
> 文件名自动截断到 50 字符（避免 `[Errno 36] File name too long`）。
> 输出目录使用 `{视频ID}_{画质标签}` 短名称。
> 详见 `scripts/download_and_transcribe.py`。

## 输出文件

**默认情况**：脚本完成后输出到 `视频转写工作区/{视频名}/`（不参与 Kodo 同步）。

**DATA_ROOT 非标准时**（pitfall 24）：如果 `DATA_ROOT` 指向笔记目录，输出文件会落在下载目录（`/home/your-user/笔记/downloads/`）而非工作区。此时 pipeline 末尾的内置 sync 步骤运行后，**文件仍留在下载目录**，需要手动移入工作区：

```bash
# 创建目标工作区目录
mkdir -p "视频转写工作区/{视频名}/"
# 移动所有输出文件（用 shutil.move 而非 mv，避免跨设备问题）
python3 -c "import shutil; shutil.move('下载目录/文件', '工作区/文件')"
```

| 文件 | 说明 |
|------|------|
| `{视频名}_转写.json` | 完整转写 JSON（包含所有片段） |
| `{视频名}_台词.md` | 带时间戳的台词 |
| `{视频名}_AI提示词.md` | AI 提示词（含完整转写内容） |
| `{视频名}_视频.mp4` | 原视频（从下载目录移入） |

AI 整理后生成的笔记复制到 vault `视频/` 目录后才参与 Kodo 同步。

## 注意事项

0. **文件名过长陷阱（2026-06-29 发现+修复）**：`video_pipeline.py` 使用 Douyin 返回的完整标题作为文件名，但抖音标题常包含长描述（如"八项奥斯卡提名|挖掘外星人入侵背后的，语言学奥秘！#影娱漫谈编辑部 降临是一部裹着外星题材的外衣……"），导致 `[Errno 36] File name too long`（Linux 文件名上限 255 字节）。**解决**：优先使用 `download_and_transcribe.py`（自带 `info.title[:50]` 截断 + CLI 参数支持），它通过 Python API 直接下载，不依赖 CDP：
   ```bash
   OMP_NUM_THREADS=4 /usr/bin/python3.11 \\
     /root/.hermes/skills/hermes/video/scripts/download_and_transcribe.py \\
     --url <URL> --quality 0 --model large-v3 --lang zh
   ```
   - 输出目录名使用 `{视频ID}_{画质标签}` 短名称，不再使用完整文件名
   - 脚本执行后自动重置默认配置为 placeholder
   - 详见 `scripts/download_and_transcribe.py`

1. 默认模型已从 medium 切换到 **large-v3**（2026-05-13），切换原因是 medium 对英文/混合语言视频转写质量差（强制当中文处理）。large-v3 自动语言检测更可靠。如需切换回 medium：传 `--model medium` 或设 `WHISPER_MODEL=medium`。
2. **转写输出路径**：工作区 `/home/your-user/笔记/视频转写工作区/` 不参与同步
3. **笔记同步**：`copy_note_to_vault.sh` 复制到 vault → `sync-notes.sh` via `sync_files.py` 3-way merge 双向同步（视频目录单向推送）
4. **Whisper 模型缓存**：修改 `HF_HOME` 后必须手动 `cp -r` 搬模型，遗漏会导致下载超时
5. **`video_download` 模块路径**：必须与 `workflows/` 同目录（基于 `__file__` 相对路径定位）
6. **同步引擎**：详见 `references/sync-files.md`
7. Whisper 模型约 1.5GB，首次加载需下载一次
8. **medium 转写耗时（2026-05-13 实测更新）**：`OMP_NUM_THREADS=4` + `compute_type=int8_float32` + `vad_filter=True` 时，NAS Intel 8505 CPU 可达约 **1:1 实时速度**（远超此前预期的 1:3）。实测数据：
   - 14:25 视频 → 15:45 (1.09x)
   - 6:12 视频 → 6:00 (0.97x)
   - 0:43 视频 → 0:40 (0.93x)
   
   速度关键因素：① `int8_float32` 量化（模型从 1.5GB 降到 ~500MB 内存带宽占用）；② `OMP_NUM_THREADS=4` 匹配 8505 的 1P+4E 混合架构（太多线程反而因 E-core 争抢而变慢）；③ `vad_filter=True` 跳过静音段落减少处理量。详见 `references/whisper-performance-tuning.md`。
   
   **large-v3** 约慢 1.5-2x（估）。**small** 约快 3-5x。
   
   51min 视频用 medium > 2h（未完成）：长视频仍建议用 small。
9. 抖音 cookies 有效期约 30 天，需在 Mac 上定期运行 `export_cookies.py` 刷新并 scp 到 NAS
10. NAS 上转写必须使用 `background=true` + `notify_on_complete=true`，避免 timeout 中断
11. 下载和转写串行执行，总内存峰值约 12GB（NAS 16GB 可承受）
12. macOS 上需先启动 Chrome debug 模式（`bash ~/.hermes/start-chrome-debug.sh`）
13. **画质选择需要用户确认（使用 clarify 工具），一分钟无回复自动选最高**
14. **Playwright 浏览器导航超时**（2026-05-13 发现+修复）：`page.goto(wait_until="load")` 等待所有资源（图片/广告/追踪器）加载完，抖音页面经常 30s 超时。已修复为 `wait_until="domcontentloaded"`（HTML 解析完即可）+ `timeout=60000`。**注意：这不是短链接 vs 完整 URL 的问题**——即使完整 URL 也可能因 load 事件超时。根本原因是 load 事件等待的资源太多。详见 `/root/.hermes/video_download/platforms/douyin.py` 第 83 行。
15. **Whisper 模型加载必须 `local_files_only=True`**（2026-05-13 发现）：不传此参数时 WhisperModel 会尝试联网验证模型版本，NAS 网络不佳会静默挂起（sleep, VmRSS < 5MB, 零 CPU）。已修复 `transcribe_nas.py` 第 114-115 行。详见 `references/whisper-model-loading-debug.md`。
16. **后台进程 + 中文内联代码坑**：`background=true` + Python `-c` 内联含中文字符串的代码时可能卡死。**优先将转写代码写入 `.py` 文件再 `background` 执行**，或前台直跑（会阻塞会话）。详见 `references/background-process-pitfalls.md`。应急脚本见 `scripts/download_and_transcribe.py`。
17. **网络限制**：所有联网操作优先使用国内镜像。详见 `references/domestic-mirrors.md`。
18. **笔记版本要求**：默认生成两个版本（`{标题}_笔记.md` + `{标题}_笔记V2.md`），不要问要不要。但用户如果明确说"只转写一个笔记"或类似的单版本要求，则按需生成一个综合完整版，不强行拆成两个。
19. **文件权限 0000 陷阱**：后台进程创建的文件的权限为 0000，因为 umask 未正确设置。写文件前执行 os.umask(0o022)，或写完后 os.chmod(path, 0o644)。**2026-05-15 修复**：video_pipeline.py 的 download_video 函数在下载完成后加了 `os.chmod(filepath, 0o644)`；transcribe_nas.py 在保存所有输出文件后也加了 `os.chmod`。详见 references/background-process-pitfalls.md。
20. **模型选择：medium vs large-v3**（2026-05-13 实测）：medium + language='zh' 对纯中文内容效果好（~1x 实时），但对英文或英中混合内容会输出繁体乱码。large-v3 + language='zh' 可正确识别英文，即使强制 zh 参数也不影响英文输出。策略：中文用 medium，英文/混合用 large-v3，不确定时用 large-v3 + 去掉 language 参数让 auto 检测。详见 `references/model-selection-guide.md`。
22. **NAS CDP 模式**（2026-05-15 发现+修复）：NAS 上使用 video_pipeline.py 下载前，必须先启动 Playwright Chromium headless 并暴露 CDP 端口。
    一键启动（推荐）：
    ```bash
    /root/.hermes/skills/hermes/video/scripts/start-chrome-cdp.sh start
    ```
    手动启动：
    ```bash
    /root/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome --headless --remote-debugging-port=9222 --no-sandbox --disable-gpu --disable-dev-shm-usage
    ```
    然后设 `CHROME_CDP_URL=http://127.0.0.1:9222`，再运行 video_pipeline.py。
    详见 `references/nas-cdp-setup.md` 和 `scripts/start-chrome-cdp.sh`。
23. **transcribe_nas.py 已修复**（2026-05-15）：之前该文件不存在导致转写失败。已创建 `/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py`，支持命令行调用、从环境变量读取 WHISPER_MODEL/WHISPER_LANGUAGE，并包含 umask+chmod 修复。现在 video_pipeline.py 的全流程（下载→转写）可以正常工作了。
24. **下载路径不一致**（2026-05-15 发现）：video_pipeline.py 的实际下载路径取决于 `DATA_ROOT` 配置。如果 `DATA_ROOT` 被设为用户笔记目录（`/home/your-user/笔记`），文件会下载到 `/home/your-user/笔记/downloads/` 而非 `/root/.hermes/downloads/`。下载完成后如果发现 `/root/.hermes/downloads/` 为空，检查 `/home/your-user/笔记/downloads/`。使用 `find /home/ -mmin -10 -name "*.mp4"` 定位刚下载的视频。
25. **CDP API 拦截失败回退方案**（2026-05-17 发现）：`video_pipeline.py` 下载时可能报 `Could not capture aweme/detail API`，即使 CDP 端口正常（`--list-qualities` 能工作）。这是因为 video_pipeline.py 靠 CDP 浏览器拦截抖音 API 请求来获取下载链接，如果浏览器会话环境不对（如 cookies 不完整、浏览器指纹触发反爬），API 拦截就会失败。**此时直接调用 Python API 仍可工作**：
    ```python
    from video_download.platforms.douyin import DouYinDownloader
    async with DouYinDownloader(state_file='...') as dl:
        info = await dl.get_video_info(url)
    ```
    遇此错误时，改用独立 Python 脚本（直接调 DouYinDownloader API）而非 video_pipeline.py 的 CDP 路径。API 本身工作正常，仅 CDP 浏览器拦截面有问题。详见 `references/cdp-api-fallback.md`。
26. **跨设备移动文件用 shutil.move**（2026-05-17 发现）：下载目录（`/root/.hermes/downloads/`）和转写工作区（`/home/.../视频转写工作区/`）可能在不同文件系统上。**不要用 `os.rename()`**，会报 `OSError: [Errno 18] Invalid cross-device link`。用 `shutil.move()` 替代：
    ```python
    import shutil
    shutil.move(str(src), str(dst))
    ```
28. **后台进程不继承环境变量**（2026-05-21 发现）：使用 `background=true` 时，`CHROME_CDP_URL`、`OMP_NUM_THREADS`、`HF_HOME` 等环境变量**不会**被后台进程继承。必须内联在命令中：`CHROME_CDP_URL=http://127.0.0.1:9222 OMP_NUM_THREADS=4 /usr/bin/python3.11 ...`。详见 `references/background-process-pitfalls.md` Problem 5。

29. **Cron job 中 emoji 文件名触发安全扫描**
    ```python
    import shutil, os, subprocess
    # 方法 A：shutil.move
    shutil.move(str(src_path), str(dst_path))
    # 方法 B：通过 subprocess 传参（可带 emoji）
    result = subprocess.run(['mv', src, dst], capture_output=True, text=True)
    ```
    也可先重命名为无 emoji 文件名再做 bash 操作。

30. **飞书/微信分享文本无 URL 陷阱**（2026-06-03 发现）：用户从抖音复制分享文本发到飞书/微信时，纯文本提取中**不包含 URL**（URL 被平台渲染为可点击链接，纯文本提取只拿到前后文字）。不要尝试用浏览器搜索或 API 搜索来找到视频——Douyin 搜索页和 Baidu 搜索都会触发 CAPTCHA（Playwright 头模式下也无法绕过）。正确做法：直接回复用户请他们单独发一下 `v.douyin.com` 格式的链接。

31. **DouYinDownloader 无搜索能力**：`video_download.platforms.douyin.DouYinDownloader` API 只有 `get_video_info(share_url)` 方法，没有按关键词搜索或按作者查找视频的功能。不要试图用 Python API 搜索，会报 `AttributeError`。需要搜索时只能通过抖音前端搜索页（但会触发 CAPTCHA，见 pitfall 30）。

32. **`--quality` 参数不支持非标准分辨率标签**（2026-06-03 发现）：`video_pipeline.py` 的 `--quality` 参数只接受 `best`, `4k`, `1080p`, `720p`, `wf` 这几种固定值。如果 `--list-qualities` 返回的选项中最高画质是 "2K" (2200×1440) 等非标准分辨率，**`--quality 2K` 会报 `invalid choice` 错误**。解决方式：用 `--select-quality <完整URL> <index>` 替代，index 从 `--list-qualities` 输出的 options 数组中获取。

33. **汽水音乐（qishui.douyin.com / music.douyin.com）链接不支持**（2026-06-24 发现）：用户从抖音音乐平台（汽水音乐）分享的链接域名是 `qishui.douyin.com/s/...` 或 `music.douyin.com/qishui/share/ugc_video?...`。DouYinDownloader 的 CDP 拦截和 Python API 均不支持此域名，会报 `AwemeNotFoundError: Could not capture aweme/detail API`。**不要尝试用 CDP 回退或修改 URL 直接重试**。解决方式：
    1. 短链接解析（`curl -sL -o /dev/null -w "%{url_effective}"`）后得到 `music.douyin.com/...` 格式
    2. 提取 `ugc_video_id` 参数值（如 `7650012557536660786`）
    3. 构造标准抖音 URL：`https://www.douyin.com/video/{ugc_video_id}`
    4. 用标准 URL 调用 `--list-qualities`、下载等全部正常

    汽水音乐上的视频在标准抖音域名下也有对应页面，内容完全一致。

## 长视频 Timeout 处理

`transcribe_nas.py` 内置 3600 秒（1h）hard timeout，长视频（>20min）容易触发。

**触发超时时的处理流程**：
1. 确认视频已下载完成（检查 `/root/.hermes/downloads/` 或工作区目录）
2. kill 失败进程后，用 `small` 模型重跑：
   ```bash
   /usr/bin/python3.11 /root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py \
     "<视频路径>" "<输出目录>" --model small
   ```
3. `small` 模型比 `medium` 快 3-5 倍，精度损失对中文内容可接受
4. 若 small 仍超时，降级为 `base` 模型

**如何判断是否在转写中卡住**：进程状态 S (sleeping) 且 VmRSS 极低（<20MB）表示在等子进程，通常是 ffmpeg/Whisper 已崩溃但父进程未退出。

34. **lifecycle guard 崩溃（2026-08-14 发现+修复）**：NAS 上以绝对路径 `/usr/bin/python3.11 ...` 调用脚本时，Hermes 的 gateway lifecycle guard 会崩溃报 `ValueError: embedded null byte`（terminal 工具直接报错，命令无法执行）。根因：guard 把 `/usr/bin/python3.11` 当成"被引用的脚本"，本地读取发现是二进制后走 remote fallback `cat` 整个二进制，解码文本里带 NUL 字节的 token 再被当作路径 → `os.open` 崩溃。已修复 `/root/.hermes/hermes-agent/cron/lifecycle_guard.py`（NUL/RuntimeError 容错 + token 过滤）和 `tools/terminal_tool.py`（本地二进制不再 cat）。**重启 gateway 后生效；生效前临时规避：用裸命令 `python3.11`（不带 `/usr/bin/` 前缀）调用脚本**，guard 不会把无斜杠的 executable 当脚本引用。

## cookies 刷新

抖音 cookies 有效期约 30 天。过期表现为：`video_pipeline.py` CDP 下载报 `Could not capture aweme/detail API`，但直接调 Python API 仍可下载（见 pitfall 25）。

### 方式 A：Playwright 扫码登录（通用，推荐首次）

```bash
# Mac 上运行
python3 ~/.hermes/video_download/export_cookies.py
# 或 CDP 模式连接已有 Chrome
python3 ~/.hermes/video_download/export_cookies.py --cdp

# 复制到 NAS
scp ~/.hermes/video_download/douyin_state.json root@<your-nas-ip>:/root/.hermes/video_download/
```

### 方式 B：Safari 登录后提取（用户偏好，适合 Mac）

依赖 `browser-cookie3`（`pip3 install browser-cookie3`），首次需在系统设置中授权终端访问 Safari。

```bash
# 直接运行（自动打开 Safari → 扫码 → 按 Enter 导出）
python3 ~/.hermes/skills/hermes/video/scripts/refresh_douyin_cookies.py

# 指定输出路径、跳过 NAS 推送
python3 ~/.hermes/skills/hermes/video/scripts/refresh_douyin_cookies.py --no-scp -o /tmp/state.json
```

该脚本包含完整的流程：打开 Safari → 等待登录 → 提取 cookies → 保存 storage_state 格式 → 可选推送 NAS。详见 `scripts/refresh_douyin_cookies.py`。
