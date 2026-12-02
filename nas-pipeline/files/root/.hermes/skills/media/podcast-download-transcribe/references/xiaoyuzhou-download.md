# 小宇宙 (Xiaoyuzhou FM) 单集音频直链提取

## 背景

小宇宙播客页面是 Next.js SSG，`https://www.xiaoyuzhoufm.com/episode/{id}` 的 HTML
内嵌完整 episode JSON（`__NEXT_DATA__` script 块），**无需登录、无需 API key**。
音频存阿里云 OSS（media.xyzcdn.net，server: Tengine）。

## 步骤

1. 抓页面：

```bash
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
curl -sL -A "$UA" "https://www.xiaoyuzhoufm.com/episode/{id}" -o /tmp/ep.html
# 200 + 页面 ~160KB 即正常
```

2. 提取直链与元数据：

```bash
grep -oE '"enclosure":\{"url":"[^"]+"' /tmp/ep.html          # 直链（推荐，结构化）
# 直链格式: https://media.xyzcdn.net/{pid}/{mediaKey}.m4a
grep -oE '"size":[0-9]+' /tmp/ep.html | head -1              # 字节数（对照下载校验）
grep -oE '"duration":[0-9]+' /tmp/ep.html | head -1          # 时长秒
grep -oE '"mimeType":"[^"]+"' /tmp/ep.html | head -1         # 通常 audio/mp4 (.m4a)
# 标题/播客名: grep '"title":"..."' 出现多次且顺序不保证（episode 标题 vs podcast 标题
# vs 主播昵称），标题较长时不要直接做文件名
```

3. 校验可下载（无需鉴权）：

```bash
curl -sI -A "$UA" "<直链>" | head   # 期望 HTTP/2 200 + content-length == 页面 size
```

公开免费节目（`payType:"FREE"` + `source.mode:"PUBLIC"` + `isPrivateMedia:false`）
直链直接可拉，无防盗链。

## 可用 JSON 字段（页面内）

| 字段 | 含义 |
|------|------|
| `enclosure.url` / `media.source.url` | 音频直链 |
| `media.size` | 字节数 |
| `media.mimeType` | audio/mp4 等 |
| `payType` | FREE / 付费 |
| `isPrivateMedia` | false=公开 |
| `duration` | 秒 |
| `title` | 单集标题 |
| `podcast.title` / `podcast.author` | 播客名 / 主播 |
| `description` / `shownotes` | 简介（纯文本）/ 富文本 shownotes |
| `transcript` / `transcriptMediaId` | **不是转写文本**，只含 mediaId → 小宇宙没有可白嫖的字幕 |
| `pubDate` | ISO 发布时间 |
| `eid` / `pid` | 单集 / 播客 id |

## 一次拿全元数据（比 grep 稳，推荐）

`grep '"title"'` 会命中 episode/podcast/主播/相关推荐等多个标题且顺序不保证；
直接解 `__NEXT_DATA__` 后递归找**同时含 `enclosure` 和 `title` 的 dict** 最可靠：

```python
import re, json
h = open('/tmp/ep.html', encoding='utf-8').read()
d = json.loads(re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', h, re.S).group(1))
def walk(o):
    if isinstance(o, dict):
        if 'enclosure' in o and 'title' in o:
            print(o['title'], (o.get('podcast') or {}).get('title'), o['duration'], o['media']['size'])
            print(o['shownotes'][:3000])          # ← 权威专有名词 + 章节时间戳
            return True
        for v in o.values():
            if walk(v): return True
    elif isinstance(o, list):
        for v in o:
            if walk(v): return True
    return False
walk(d)
```

### 用 shownotes 校正 ASR 专有名词（必做步骤，见 SKILL.md [5b]）

`shownotes` 是富文本 HTML，含三类可用信息：
- **嘉宾/主播权威写法**：`嘉宾 | 昊阳（十七）…`、`主播 | twotwo` — 拿去比 ASR 写的
  音近名（本例 ASR 全篇写 `浩洋/浩燕 H-O-Y-A-N`，正字是 **昊阳**）
- **章节小标题**：`Part 1：最有发言权的，也许是前任` — 可按它给原文全文切分/加目录
- **带秒锚点的时间戳**：`<a class="timestamp" data-timestamp="66">01:06</a>`
  — 可交叉验证 Whisper 段落时间轴是否漂移

## 坑

- 标题可能含长描述（| 分隔、emoji、超长），**目录/文件名用短标题**（如 `{播客}_{嘉宾}`），
  避免 `File name too long` 与 emoji 触发安全扫描。
- 付费/私有节目（isPrivateMedia=true）未验证，大概率需要登录态或直接不可下。
- 下载文件为 `.m4a`（AAC），faster-whisper/PyAV 直接支持，无需转 mp3/wav。
