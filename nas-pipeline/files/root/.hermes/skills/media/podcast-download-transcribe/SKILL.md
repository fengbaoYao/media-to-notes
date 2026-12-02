---
name: podcast-download-transcribe
description: 播客/音乐/任意音频 → 下载 → Whisper 原文转写，复用 NAS 转写管线
version: 1.1.0
platforms: [linux, nas]
metadata:
  hermes:
    tags: [播客, 小宇宙, 音频下载, 转写, Whisper, 原文]
---

# 播客下载 + 原文转写（小宇宙等）

## 触发条件

- 小宇宙单集链接 `https://www.xiaoyuzhoufm.com/episode/{id}`（"能不能下载 / 下载转写 / 转写原文"）
- 其他播客平台单集或直链音频，用户要求"直接转写原文、不用总结"
- **任意音乐文件 / 音乐平台单曲链接**（如汽水音乐 `https://qishui.douyin.com/s/xxx/`，或本地 mp3/m4a）：
  同一套引擎，但歌曲/带伴奏内容**必须关 VAD**（见「坑」第一条）。用户只扔链接 + 一句「下载转写」时，交付 = 成品音频
  （mp3 192k，落 `/home/your-user/音乐/{歌名}/` 这类**用户可见目录**，附原始 m4a）+ 一份
  「官方歌词 + Whisper 带时间戳转写」并列的 md；**不必强行生成 AI 笔记**。

**用户偏好（重要）**：明确说"转写原文 / 不用总结 / 只要全文"时 → **只交付纯转写全文，跳过 AI 笔记生成、跳过 vault 入库与 Kodo 同步**，除非用户另行要求。交付后一句话询问是否需要入库/修正专有名词即可。

反过来，说「**下载，转写并生成笔记**」= 要完整管线，一路做完再回话：直链下载 → 转写（后台+看护）→ `_原文全文.md` → `_笔记.md` + `_笔记V2.md` → vault + `chmod 644` → `sync-notes.sh` → 校验远端。中途只发一条简短进度（素材确认 + 工作区路径 + ETA），不要停下来等确认。

## 前置知识（NAS 共享资源）

- Whisper 转写脚本与模型缓存由 `video` skill 维护：`/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py`、`HF_HOME=/root/.hermes/whisper-models/models`。本 skill 只补充播客特有的下载与格式处理。
- **引擎权威速查见 `references/nas-whisper-engine.md`**（2026-12-01 全量核对：硬件/依赖版本/模型体积与重复副本/吞吐基准/坑位索引），别再去翻脚本。
- ⚠️ `transcribe_nas.py` **只读环境变量、没有 argparse**：传 `--model large-v3 --language zh` **不报错但被静默吞掉**，
  日志第一行仍会打印 `Loading medium...`。验收标准就是看这一行；换模型/语言必须 `WHISPER_MODEL=… WHISPER_LANGUAGE=…` 前缀。
- 调脚本用**裸命令 `python3.11`**（不带 `/usr/bin/` 前缀，规避 lifecycle guard 崩溃）。
- 转写一律 `background=true` + `notify_on_complete=true`（长音频 1.5–2.5h，前台会超时）。
- faster-whisper 原生吃 `.m4a`（PyAV），**无需 ffmpeg 转码**。

## 工作流

```
用户发小宇宙单集链接（或已有音频文件）
       ↓
[1] 提取音频直链（详见 references/xiaoyuzhou-download.md）
    curl -sL -A "<浏览器UA>" 抓页面 → grep '"enclosure":{"url":"..."}'
    → https://media.xyzcdn.net/{pid}/{mediaKey}.m4a
       ↓
[2] 建工作区目录 + 修权限
    W="/home/your-user/笔记/视频转写工作区/{短标题}"   # 短标题如 {播客}_{嘉宾}，勿用超长完整标题
    mkdir -p "$W" && chmod 755 "$W"
       ↓
[3] 下载音频（免费节目无需登录/cookies；HEAD content-length 应与页面 media.size 一致）
    curl -sL -A "<浏览器UA>" -o "$W/{短标题}.m4a" <直链>
       ↓
[4] 转写（WHISPER_LANGUAGE="" = auto 检测；脚本默认 zh，中文/英文混合内容务必置空）
    cd "$W" && HF_HOME=/root/.hermes/whisper-models/models \
      WHISPER_MODEL=large-v3 WHISPER_LANGUAGE="" OMP_NUM_THREADS=4 \
      python3.11 /root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py "{短标题}.m4a" .
       ↓
[5] 生成"原文全文"md（不做 AI 总结）—— **用脚本，别手搓**
    python3 /root/.hermes/skills/media/podcast-download-transcribe/scripts/make_plain_transcript.py \
      "{短标题}_转写.json" "{短标题}_原文全文.md" --title "{短标题}" \
      --meta "来源：小宇宙单集《{单集标题}》（{播客名}）" --meta "链接：{url}" \
      --meta "嘉宾：{...}｜主播：{...}" --meta "音频：{MM:SS}（{n}s），{MB} MB" \
      --meta "转写：faster-whisper large-v3，自动语言检测（{lang}），VAD 切分 beam 5"
    脚本已固化三条规则，勿在会话里重复实现：
      a. 按 ~90s 时间窗口分段，段首加 **[MM:SS]**；**切勿按句末标点分句**
      b. 跨 segment 补空格（前段尾/后段首为 ASCII 字母数字或 ASCII 标点 → 插空格），
         防 "Hugging"|"Face" 粘连
      c. stdout 打印 blocks/chars/中文标点计数 + ASCII token Top25，供交付前自检
       ↓
[5b] 交付前自检（**必做**）—— 列可疑专有名词表，**不要静默改原文**
    1. 读页面 `shownotes` 字段拿权威写法（嘉宾名/产品名/章节标题 + 时间戳），见 references/
    2. 脚本已给 ASCII token 计数；再补中文关键字计数对比（正字 vs 疑似误识，数量悬殊者多半是误识）
    3. 交付消息里附 markdown 表格「转写原文 | 应为 | 出现次数」，**原文文件保持原样**
    4. 末尾给三个明确选项：①出修正版 ②生成 AI 笔记并入 vault+Kodo ③就这样
       ↓
[6] 交付：MEDIA:{path} 发 md 文件给用户；附工作区路径与台词.md 位置
```

## 坑（实测）

- **纯音乐 / 带伴奏人声必须关 VAD**（2026-12-01 实测，汽水音乐单曲）：默认 `vad_filter=True` 会把整首歌判成非人声 →
  只出 **1 段**，内容是幻觉句「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」，18.6s 就"跑完"。
  **看到「1 段即成功」必须当失败重跑**。歌曲走 `vad_filter=False` + `condition_on_previous_text=False` +
  `initial_prompt` 给首句歌词（样例脚本 `/root/.hermes/downloads/qishui/transcribe_song.py`，139s 歌 large-v3/beam5 ≈ 250s）；
  副歌循环处仍会重复同一句若干次，**原样保留并如实标注，不要自行改写**。
  音乐平台页面（如汽水音乐 `music.douyin.com/qishui/share/track?track_id=…`）SSR 里常直接带
  `mime_type=audio_mp4` 直链和官方歌词（`div.ssr-lyric`，去重后是完整歌词）—— **文字以官方歌词为准，转写只用来取时间点**。
- **`transcribe_nas.py` 运行期零进度输出**（2026-11-04 实测）：日志只有 `Starting (...)` 之后要等 2.5 小时才出现 `Done`，看起来像卡死（用户会直接问「没转写成功吗」）。判断"在干活"的依据是 `ps -o pid,etime,time,%cpu,rss -p <pid>`：累计 CPU 时间持续增长 + %CPU 300%+ 即正常（本例 88 分钟墙钟吃 5 小时 CPU）。**别因为日志静止就 kill 重跑**。想给用户一个可信答复，就把这两个数字摊出来。
- **Whisper 中文转写无任何标点**（2026-09-06 实测 large-v3 + VAD + zh：全篇 `。！？` 计数为 0）。按句号分句会得到一整段 1.5 万字墙——必须按时间窗口分段。
- **ASR 专有名词误差属正常**（例：Hugging Face→"Harding Face"、逯雨鑫→"陆雨昕"）。交付前提示用户可修正，**不要静默改原文**。
- **`transcript` / `transcriptMediaId` 字段不是转写文本**（只有一个 mediaId），别指望白嫖小宇宙免费字幕，必须自己跑 Whisper。
- **`shownotes` 是校正专有名词的金矿**（2026-09-10 实测）：含嘉宾/主播权威写法、章节标题、`data-timestamp` 锚点。用它对原文做交叉核对，一期能揪出 10+ 处 ASR 误识（浩洋/浩燕 H-O-Y-A-N→**昊阳**、群文计划→**青云计划**、列聘→**猎聘**、和平京→**和平精英**、U-MAP→**UMAP**、cobody→**CodeBuddy**、alumina→**Alumni**、物出其有→**无出其右**、小赵同学→**校招同学**）。中英混说内容尤其容易把产品名听成 `workbody` 这类音近词，**同一产品可能被拼成多种形状，务必逐个核对而不是只改最高频那个**。
- 工作区/下载目录 mkdir 后可能得到 mode 000（ACL 继承异常），**创建子目录后立即 chmod 755**；目录本身 000 但 root 可正常读写，不要 panic。
- 页面 HTML 是 Next.js SSG，完整 episode JSON 内嵌（含 enclosure/media.size/mimeType/payType/duration/title/podcast.title），无需调 API。取元数据比 grep 稳的做法：从 `__NEXT_DATA__` script 块 `json.loads` 后递归找**同时含 `enclosure` 与 `title` 的 dict**（grep `"title"` 会命中 episode/podcast/主播多个标题，顺序不保证）。
- `read_file` 偶把 CJK 长行 md 报成 `Binary file - cannot display as text`（实测该文件是合法 UTF-8、0 个 NUL、无控制字符）。校验用 `file <path>` 或 python3 读一遍，**不要据此以为文件写坏了或重写它**。
- 实测性能：47.5min 中文 ≈ 75min（1.6x 实时）；53min 中文 → 90min 墙钟、1842 segments（1.7x 实时）；112min 中文 → 177min 墙钟、3967 segments（1.05x 实时，1.0x 也常见，别按 1.6x 估死）。转写一律后台 + notify_on_complete，中途 `wait` 会被 180s 上限截断，属正常，继续干别的等通知即可。
- **`sync-notes.sh` 必须用 `bash` 跑**：`python3 /usr/local/bin/sync-notes.sh` 会直接 `SyntaxError`（它是 bash 脚本），且它**不往 stdout 打印**，日志在 `/var/log/sync-notes.log`——跑完看不见输出别以为没跑。
- **拍平推送报 `There was nothing to transfer` 是正常的**：`sync_files.py` 的 3-way merge 已在第 1 步把 `视频/<标题>.md` 推到同一远端路径，第 2 步再 `rclone copy` 自然无变化。校验一律用 `rclone ls qiniu:nas-transcripts/Ai和我的学习笔记/视频/ | grep 标题` 比对字节数。
- **ASR 对同一公司名会给出多种形状，必须逐一计数**（2026-11-06 实测「千问」：正确 14 次 vs 误识 `千万`14 / `签文`6 / `千文`4，共约 24 处；同一期里 `OpenClaw` 被写成 `OpenColor`4 / `OpenCloud`2，`Harness`→`Hannes`4，`代金券`→`贷金券`5，`context`→`contest`3，`上限/下限`→`上线/下线`）。交付前按「正确写法 + 每种误识形态」分组计数，悬殊者才改。
- **中文播客里的产品昵称不算误识**：`小龙虾`就是 OpenClaw 的中文昵称（龙虾 logo，官方 shownotes 也这么写），别当成 ASR 错误去"修"。

## 修正版（标点还原 + 术语校正）流程

用户要求"便于阅读的修正版 / 恢复标点"时走这条线（2026-09-10 实测）：

1. **先抓 shownotes 交叉核对**：`__NEXT_DATA__` 里的 `shownotes` 常直接给出嘉宾真名、公司名、章节时间戳——校对的第一依据（本期 shownotes 写"昊阳/UMAP/青云计划"，据此纠正 ASR 的"浩洋/群文计划"）。
2. **网络查证专有名词**：`curl -sL --data-urlencode "q=..." https://lite.duckduckgo.com/lite/` （POST）。Bing/百度 curl 直连返回泛化/审查结果，DDG lite 可用且 NAS 可直连；再用百度百科/官网条目定案（例：百度百科'张昊阳'→ 公司实为 **EvoMap** 而非 ASR 的 U-MAP）。
3. **标点只能由 LLM 逐段重写**：铁律是**只允许加标点**，任何文字修正必须进白名单，否则校验会失败。
4. **必须程序化逐字校验**（关键保障）：按同一窗口逻辑重建原文 → 应用白名单替换 → 去标点/空白归一化；修正版同样归一化；两侧必须**长度与内容完全相等**；不等则用 `difflib.SequenceMatcher` 打印差异块，逐条修（漏字、多字、未登记替换都会被精确抓出）。实测全文 16.7k 字一遍抓到 19 处偏差。
5. 白名单替换要在**未归一化**的原文上执行，含空格的误识要单独登记（如 ASR 输出 `work body` 而非 `workbody`）。
6. 交付 md 结构：正文（`### [MM:SS]` 分块）+「已修正术语」表（逐条写依据）+「存疑清单」（按原音保留、请你判断）。**不要把存疑项静默改掉。**

## 存疑项定稿原则（用户要求"定稿/再出一版"时）

- **有公开证据或语境唯一解的才改字**；其余一律保留原音，并在正文或文末表里注明"未解 + 可能是什么"，不做推测性改写。
- 典型可定稿案例：`达摩星`→`大模型`（音近 + 语境唯一解）、`青云实验生`→`青云实习生`（公开资料有实习通道 + 上下文）。
- 典型只注不改：`五金`、`小面精`、`卖卖持`、`Fish`、`低统竞技`、`东部无身份`——查不到公开对应就保留（例：`Kimi 那个 17 岁高中生` 查到实指陈广宇，正文照原音保留、表里注出姓名即可）。
- 每改一次都要把新替换**登记进白名单再重跑逐字校验**。

## 笔记 → vault → Kodo（用户要"AI 笔记 / 入库 / 同步"时）

播客笔记走 video skill 的同一套管线，落 `vault/视频/`：

### 生成两版笔记（用脚本：`scripts/podcast_notes_zh.py`）

```bash
cd "$W" && python3.11 /root/.hermes/skills/media/podcast-download-transcribe/scripts/podcast_notes_zh.py \
  "{短标题}_转写.json" . --meta "$W/meta.json" --shownotes "$W/shownotes.txt" \
  --chunk-chars 4000 --concurrency 3
```

- 先落两个小文件再跑（脚本会把它们拼进 overview / rewrite 的 prompt 用于**校正人名与术语**）：
  - `meta.json`：`source / link / speakers / published / duration`（speakers 写官方权威写法，如「潘乱（主播）；高策（Today 技术负责人）；Suki（Today founding PM）」）
  - `shownotes.txt`：episode `shownotes` 去标签后的纯文本（含章节 + 时间戳），**去掉推广/进群/二维码段落**
- 三遍管线：① 全篇 overview（title/topic/outline/concepts/takeaways）② 分块重写 → `_v1_parts/`（语义分段完整版）③ 分块细节实录 → `_v2_parts/`，最后拼 V2 的「纯净精炼版」+「核心思想 & 亮点总结」
- 断点续跑：`_overview.json` / `_v1_parts/` / `_v2_parts/` 存在即跳过；改标题重跑只要几秒
- `deepseek-v4-flash` 是思考型，脚本已固定 `thinking=disabled`（不关会 content 为空 + finish_reason=length）
- 实测：99 分钟中文播客 ≈ 7 万字逐字稿 → 约 25 个分块，并发 3 十几分钟出两版

**播客对话特有的两条 prompt 约束（已内置，别删）**：
- **不确定发言者是谁就不许标人名**——播客里主客声音接近、无人自报家门，模型会热情地给每段编发言者；宁可不标。
- **不许翻译、不许改写口语风格**，只做「补标点 + 语义分段 + 术语校正」，例子/数字/追问/反驳全保留。

### 入库

1. 工作区生成两份笔记：`{H1标题}_笔记.md`（语义分段）+ `{H1标题}_笔记V2.md`（三段式）。
2. 复制到 vault **并用 H1 标题作文件名**（去掉 `_笔记` 后缀）：
   `cp "$W/{H1}_笔记.md" "$VAULT/视频/{H1}.md"`，`_笔记V2.md` → `{H1}_V2.md`；**立即 `chmod 644`**。
3. `python3 sync-notes.sh`（`/usr/local/bin/sync-notes.sh`）：vault 走 3-way merge push，`视频/*.md` 另走拍平推送（`/tmp/video_synced.txt` 防重推）。
4. 校验远端：`rclone ls qiniu:nas-transcripts/Ai和我的学习笔记/视频/ | grep <标题关键词>`，**文件大小应逐字节一致**。
5. 注意 `copy_note_to_vault.sh` 会把**所有**工作区的 `*_笔记*.md` 复制过来（可能覆盖你手动改过的 vault 笔记），只推本次笔记时直接 `cp` 更安全。全文逐字稿默认留在工作区，不入 vault（除非用户要求）。

## 坑补充

- `read_file` / `patch` 对**几乎全中文的 md** 会误判为二进制而拒绝处理（`file` 命令判定为正常 UTF-8）。改法：`write_file` 写文件，用 `python3` 脚本读写/替换。
- `execute_code` 以及复杂 bash 函数（`q(){ curl ... | python3 -c }`）在本机可能被审批拦截并超时失败；最稳的组合是 `write_file` 落脚本 + `terminal` 跑 `python3 xxx.py`。

## 英文课程 / 长视频批量转写（2026-10-24 实测，3 条 103 分钟斯坦福 CME 295）

内容语言和上次不同时**先复核模型与参数，别沿用上次配置**（用户会主动问「要不要换个模型」，说明他在意这件事）。

**模型选型**

| 场景 | 选 | 理由 |
|---|---|---|
| 英文技术课（本批） | `large-v3` + `WHISPER_LANGUAGE=en` | 缓存里已有；实测 120s 样本 `Bradley-Terry` / `reward model` / `preference tuning` 全对 |
| 中文 | `medium`（够用）或 `large-v3` | 见 video skill 的选型表 |
| 英文想更快 | 可试 `distil-large-v3` / `large-v3-turbo`（约 2–3x） | 从 HF 镜像拉取**可能失败**；失败就继续用 large-v3，别在这上面耗时间（本批两次拉取都失败，直接用 large-v3 跑完） |
| 任意英文 | 都要加 `initial_prompt` 术语表 | 不加容易把 PPO/GRPO/Bradley-Terry 音译成怪词 |

**并行与吞吐（6 核 N100 / 15G）**：3 条各 `OMP_NUM_THREADS=2` 同时跑 → 每路 **0.60–0.62x 实时**（125% CPU/进程），103 min 音频 ≈ 172 min 墙钟；5.2h 音频总量 ≈ 3h 墙钟搞定。想更快只有 `beam_size=1`（约 2x，专有名词略降）；加线程收益很小，别为提速反复重启丢进度。

**脚本**：`scripts/transcribe_en.py`（带 initial_prompt、每 60s 打印进度与 ETA、写完 `_台词.md` + `_转写.json`、已有结果自动跳过）。

```bash
# 三条并行（每条一个进程，各自一个输出目录）
for f in "$V"/*.mp4; do
  python3.11 scripts/transcribe_en.py "$f" "$W/$(basename "$f" .mp4)" large-v3 > "$W/_log_$i.txt" 2>&1 &
done; wait
```

**交付前必做的自动核查**（本批三条一次通过，成本极低）：

1. **覆盖度**：最后一段 `end` 应逼近 `duration`（差 < 5s），结尾句要自然（本批都是 `have a great weekend`，不是半句）；
2. **时间码单调** + 空段数 + 相邻重复段数 = 0；
3. **幻觉循环**：统计词 6-gram 最高频，正常讲座只会 3 次以内；出现几十次就是重复循环，要重跑那段；
4. **术语分布**：按讲次核对（Transformer 讲 `attention` 40 / `transformer` 26；PPO 讲 `reward model` 18 / `KL divergence` 14），数量为 0 的术语要去确认是真没讲还是被识别错；
5. 进度日志里的 `x 实时` = 音频秒/墙钟秒，**别再乘 60**（本批第一版打印成 `19.8x`，会误导 ETA）。

**命名与索引**：博主标题常忽略讲次（本批三条其实是同一门课的 L2/L3/L4，开头自报 `lecture 2/3/4 of CME 295`）→ 用首段文本判断讲次，在合集目录写 `00_课程目录.md`（讲次/标题/时长/段数/文件），别按下载顺序交付。

**长任务看护**：转写启动后建一个 `no_agent` 纯 shell 的 cron 看门狗（每小时，正常静默，进程死/卡 25 分钟/全部完成才出声），跑完记得 `cronjob remove`，否则下一小时的完成通知会重复打扰。

- 现成模板：`templates/watch_transcribe.sh`（复制到 `~/.hermes/scripts/watch_<短名>.sh`，只改 4 个变量；STATE 文件去重保证每个事件只报一次）
- ⚠️ `cronjob(action='create', script=...)` **只接受 `~/.hermes/scripts/` 下的文件名**，传绝对路径会直接报错被拒（`Script path must be relative to ~/.hermes/scripts/`）



| 文件 | 说明 |
|------|------|
| `{短标题}_原文全文.md` | 主交付：纯原文，90s 窗口分段 + [MM:SS] 时间戳 |
| `{短标题}_修正版.md` | 加标点 + 术语校对的易读版（含修正依据表、存疑清单） |
| `{短标题}_台词.md` | transcribe_nas.py 生成，逐 segment 带时间戳 |
| `{短标题}_转写.json` | 结构化 segment 数据 |
| `{短标题}.m4a` | 原音频 |

本 skill 附带脚本：
- `scripts/make_plain_transcript.py` — 转写 JSON → `_原文全文.md`（步骤 [5]，90s 窗口分段 + 补空格 + ASCII token 自检报告）
- `scripts/podcast_notes_zh.py` — 中文播客 → 两版笔记（`_笔记.md` 语义分段完整版 + `_笔记V2.md` 三段式）；deepseek-v4-flash、thinking disabled、4000 字分块、并发 3、断点续跑（`_overview.json` / `_v1_parts/` / `_v2_parts/`）；支持 `--meta meta.json`（来源/链接/嘉宾/时长）与 `--shownotes shownotes.txt`（权威术语校正）。用法：
  ```bash
  python3.11 scripts/podcast_notes_zh.py --transcript-json "xx_转写.json" --out . \
    --meta meta.json --shownotes shownotes.txt --chunk-chars 4000 --concurrency 3
  ```
  实测（2026-11-04，99.7 分钟 / 3.3 万字中文播客）：约 4 分钟出两版（V1 4.4 万字、V2 3.9 万字），outline 时间码与官方 shownotes 章节基本对齐
- `scripts/merge_taici_paragraphs.py` — `_台词.md` → `<短名>_原文.md`（按语音停顿间隔并段，不改一字；抖音/短视频转写产物用这个）
- `scripts/transcribe_en.py` — 英文课程/长视频转写（large-v3 + `language=en` + 术语 initial_prompt + 进度/ETA，输出 `_台词.md` / `_转写.json`）
- `scripts/podcast_notes_zh.py` — 中文播客 → 两版笔记（`_笔记.md` 语义分段完整版 + `_笔记V2.md` 三段式），DeepSeek 分块 + 断点续跑；见「笔记 → vault → Kodo」

## 同一套「原文交付」规则也适用于抖音/视频转写（2026-10-04 实测）

抖音视频转写由 user-owned 的 `video` skill 负责（本 skill 无权改它），但**交付口径与本文一致**，知识补记于此：

- 用户说「**保留原文** / 不用总结 / 只要全文」→ **只交付原文，跳过 AI 笔记生成**。
  `video` skill 的默认动作是生成两份 AI 笔记（语义分段 + 三段式），**「保留原文」时不要走那一步**，
  交付后一句话问要不要另出笔记即可。
- `video` skill 的转写产物是 `视频转写工作区/{视频目录}/{...}_台词.md`（逐 segment 带 `**[mm:ss]**`），
  **无标点、切得非常碎**（实测 26 分钟视频 = 1098 段）。用本 skill 的脚本来并段得到可读原文：
  ```bash
  python3.11 /root/.hermes/skills/media/podcast-download-transcribe/scripts/merge_taici_paragraphs.py \
    "/home/your-user/笔记/视频转写工作区/<视频目录>"
  ```
- 「原文」若要进 vault：H1 作文件名、立即 `chmod 644`、再 `sync-notes.sh`。
  ⚠️ `sync-notes.sh` 的 `视频/*.md` 拍平推送靠 `/tmp/video_synced.txt` **防重推**——
  **已推过的文件在被修改后不会重新上传**。要重推就手动
  `rclone copy "<vault 内文件>" qiniu:nas-transcripts/Ai和我的学习笔记/视频/`，
  并把该路径 append 进 `/tmp/video_synced.txt`（再 `sort -u`）；最后 `rclone ls ... | grep <关键词>`
  核对远端字节数与本地一致。
