#!/usr/bin/env python3.11
"""把中文播客逐字稿整理成两个版本笔记（语义分段完整版 / 三段式）。

用法:
  python3.11 podcast_notes_zh.py --transcript-json <xx_转写.json> --out <目录> \
      [--title "标题"] [--meta meta.json] [--shownotes shownotes.txt] \
      [--chunk-chars 4000] [--concurrency 3]

产物:
  {title}_笔记.md      语义分段完整笔记（保留全部信息）
  {title}_笔记V2.md    三段式（纯净精炼 / 原对话细节实录 / 核心思想）

要点:
  - deepseek-v4-flash 是思考型模型，必须传 thinking=disabled，否则 content 为空
  - 断点续跑：_overview.json 与 _v1_parts/ _v2_parts/ 存在即跳过
  - 中文播客不翻译；只做「补标点 + 语义分段 + 术语校正」，全部信息保留
"""
import argparse, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENV_FILE = "/root/.hermes/.env"
BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
MODEL = os.environ.get("NOTES_MODEL", "deepseek-v4-flash")


def load_env(path=ENV_FILE):
    env = {}
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def call_llm(key, prompt, max_tokens, timeout=900):
    body = {"model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3, "max_tokens": max_tokens,
            "thinking": {"type": "disabled"}}
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                BASE.rstrip("/") + "/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.load(r)
            ch = data["choices"][0]
            content = (ch.get("message") or {}).get("content") or ""
            if not content.strip():
                raise ValueError(f"空响应 finish={ch.get('finish_reason')}")
            if ch.get("finish_reason") == "length":
                raise ValueError("输出被 max_tokens 截断")
            return content.strip()
        except Exception as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise last


def strip_fence(t):
    t = t.strip()
    t = re.sub(r"^```(?:markdown|md|json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    return t.strip()


TS_RE = re.compile(r"\[(\d{2}):(\d{2})(?::(\d{2}))?\]")


def ts_seconds(s):
    m = TS_RE.match(s.strip())
    if not m:
        return None
    if m.group(3) is not None:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return int(m.group(1)) * 60 + int(m.group(2))


def hhmmss(sec):
    sec = int(sec)
    return f"{sec//3600:02d}:{(sec%3600)//60:02d}:{sec%60:02d}"


def snap_outline(ov, lines):
    marks = []
    for ln in lines:
        m = TS_RE.search(ln)
        if m:
            marks.append(ts_seconds(m.group(0)))
    marks = sorted(set(x for x in marks if x is not None))
    for o in ov.get("outline", []):
        sec = ts_seconds(str(o.get("ts") or ""))
        if sec is None or not marks:
            o["ts"] = None
            continue
        best = min(marks, key=lambda x: abs(x - sec))
        o["ts"] = f"[{hhmmss(best)}]"
    return ov


OVERVIEW_PROMPT = """下面是一期**中文播客**的完整逐字稿（每行以 [HH:MM:SS] 时间码开头，时间码是原文自带的分段点）。

{speakers}
请只依据原文做全篇分析，不要臆造。输出一个 JSON 对象：
{{
  "title_zh": "18-30 字的中文标题，准确概括本期内容（不要标题党）",
  "topic": "一句话概括这期播客在谈什么",
  "outline": [{{"ts": "该小节开始时原文出现过的 [HH:MM:SS]（只能取原文里出现过的值；无法确定填 null）", "title": "小节标题（6-16 字中文）", "point": "这一小节讲了什么（一句话中文）"}}],
  "concepts": ["核心概念/术语/产品名（英文词保留原形，8-25 个，按重要性排序）"],
  "takeaways": ["6-10 条最值得记住的要点（每条一句中文，尽量带上原文的关键数字/结论）"]
}}
要求：outline 按时间顺序覆盖全篇，条数按内容多少自然决定（一般 8-20 条）。
不要输出解释，只输出 JSON。

逐字稿：
{payload}"""

REWRITE_PROMPT = """下面是一期**中文播客**逐字稿的第 {part}/{total} 段（每行以 [HH:MM:SS] 时间码开头）。

请把它整理成**可读性强的中文笔记正文**（Markdown）：
1. **不要翻译、不要改写口语风格**：保留对话的语气、举的例子、双方的追问与反驳；
2. **必须保留全部信息**：所有观点、例子、数字、产品名、人名、公司、推演过程都不能丢；不要压缩成提纲，不要写成摘要；
3. 补全标点（原文几乎没有标点），按语义划分自然段（每段 2-6 句）；话题转换处可用 `### 小标题`（6-16 字）；
4. 只修正语音识别错误与专有名词错字（如 Today、Personal Agent、Monica、Manus、Grok、微信、WhatsApp 等按权威写法），**不要改动说话人的实质表达**；
5. 不要写「这段讲了」「嘉宾认为」之类的元话语，直接呈现内容；
6. 无法确定是主播还是哪位嘉宾在说时，**不要标注人名**（宁可不标也不要臆造发言归属）；
7. 每个自然段开头保留对应的时间码，格式 `[HH:MM:SS]`（取该段起始行的时间码）。

全篇主题：{topic}
全篇大纲：
{outline}{shownotes}
只输出整理后的 Markdown 正文，不要 JSON、不要代码块包裹、不要任何说明文字。

逐字稿片段：
{payload}"""

DETAIL_PROMPT = """下面是一期**中文播客**逐字稿的第 {part}/{total} 段（每行以 [HH:MM:SS] 时间码开头）。

请写成**「原对话细节实录」的一段中文文本**（Markdown）：
1. 按原文顺序，把这一段里出现的所有观点、例子、数字、产品名、追问与回应都记下来，条理清晰（可用 `-` 列表 + `**加粗关键词**`）；
2. 比"摘录"细，但允许合并重复表述；不允许漏掉任何一个具体例子或数字；
3. 每条尽量带时间码，格式 `[HH:MM:SS]`；
4. 关键英文术语保留原词；不确定发言者是谁时不要标注人名；
5. 不要评价、不要加原文没有的内容。

全篇主题：{topic}
全篇大纲：
{outline}

只输出 Markdown 正文，不要任何说明文字。

逐字稿片段：
{payload}"""

REFINE_PROMPT = """下面是一期中文播客的全篇大纲与提炼要点。

请写一段**「纯净精炼版」**中文总结（500-800 字，Markdown 段落即可，不要列表堆砌）：
- 这期播客到底在谈什么、核心论断是什么；
- 嘉宾给出的判断/方法/框架（用原文术语）；
- 一句话结论。
只依据下面材料，不要发挥。

主题：{topic}
大纲：
{outline}
要点：
{takeaways}
核心概念：{concepts}"""

INSIGHT_PROMPT = """下面是一期中文播客的大纲、要点与核心概念。

请写**「核心思想 & 亮点总结」**（Markdown，700-1200 字）：
1. `## 最核心的洞见`（3-5 条，每条一句话 + 一句解释）
2. `## 方法论 / 产品判断框架`（把对话里出现的框架用层级或流程表达出来）
3. `## 值得记住的金句或类比`（3-6 条，尽量贴近原话）
4. `## 分歧与未解问题`（对话中双方有分歧、或明确说"还没想清楚"的地方；原文没提就写「原文未涉及」）
不要编造原文没有的事实。

主题：{topic}
大纲：
{outline}
要点：
{takeaways}
核心概念：{concepts}"""


def split_chunks(lines, budget):
    chunks, cur, size = [], [], 0
    for ln in lines:
        if size + len(ln) > budget and cur:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(ln)
        size += len(ln) + 1
    if cur:
        chunks.append(cur)
    return chunks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcript-json", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--meta", default="")
    ap.add_argument("--shownotes", default="")
    ap.add_argument("--chunk-chars", type=int, default=int(os.environ.get("NOTES_CHUNK_CHARS", "4000")))
    ap.add_argument("--concurrency", type=int, default=int(os.environ.get("NOTES_CONCURRENCY", "3")))
    args = ap.parse_args()

    env = load_env()
    key = env.get("DEEPSEEK_API_KEY", "")
    if not key:
        sys.exit("缺少 DEEPSEEK_API_KEY（/root/.hermes/.env）")

    meta = {}
    if args.meta and Path(args.meta).exists():
        meta = json.load(open(args.meta, encoding="utf-8"))
    shownotes_txt = ""
    if args.shownotes and Path(args.shownotes).exists():
        shownotes_txt = Path(args.shownotes).read_text(encoding="utf-8").strip()[:6000]

    speakers = ""
    if meta.get("speakers"):
        speakers = f"本期嘉宾/主播（权威写法，用于校正人名）：{meta['speakers']}\n"
    if shownotes_txt:
        speakers += f"节目官方 shownotes（权威专有名词与章节时间戳，可用于校正）：\n{shownotes_txt[:3000]}\n"

    segs = json.load(open(args.transcript_json, encoding="utf-8"))
    lines = [f"[{hhmmss(s['start'])}] {s['text']}".replace("  ", " ") for s in segs]
    full_text = "\n".join(lines)
    print(f"[input] {len(segs)} segments, {len(full_text)} chars, "
          f"duration {hhmmss(segs[-1]['end'])}", flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # 1) overview
    ov_path = out / "_overview.json"
    if ov_path.exists():
        ov = json.load(open(ov_path, encoding="utf-8"))
    else:
        raw = strip_fence(call_llm(key, OVERVIEW_PROMPT.replace("{payload}", full_text)
                                   .replace("{speakers}", speakers), 4000))
        obj = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
        ov = snap_outline(obj, lines)
        json.dump(ov, open(ov_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[overview] {ov.get('title_zh')} | {len(ov.get('outline', []))} 节", flush=True)

    title = args.title or ov.get("title_zh") or "播客笔记"
    outline_txt = "\n".join(
        f"- {o.get('ts') or ''} {o.get('title')}：{o.get('point')}" for o in ov.get("outline", []))
    take_txt = "\n".join(f"- {x}" for x in ov.get("takeaways", []))
    conc_txt = "、".join(ov.get("concepts", []))
    topic = ov.get("topic", "")
    shownotes_block = f"\n官方 shownotes（可用于校正术语）：\n{shownotes_txt}\n" if shownotes_txt else ""

    chunks = split_chunks(lines, args.chunk_chars)
    total = len(chunks)
    print(f"[chunks] {total} × ~{args.chunk_chars} chars, concurrency={args.concurrency}", flush=True)

    def do(chunk, kind, idx=1):
        payload = "\n".join(chunk)
        tpl = REWRITE_PROMPT if kind == "v1" else DETAIL_PROMPT
        p = (tpl.replace("{part}", str(idx)).replace("{total}", str(total))
             .replace("{topic}", topic).replace("{outline}", outline_txt)
             .replace("{shownotes}", shownotes_block).replace("{payload}", payload))
        for attempt in range(3):
            try:
                return strip_fence(call_llm(key, p, 9000))
            except Exception as e:
                print(f"[retry {kind}] {e}", flush=True)
                time.sleep(2)
        return ""

    def run_all(kind):
        cache = out / f"_{kind}_parts"
        cache.mkdir(exist_ok=True)
        todo = []
        for i, c in enumerate(chunks, 1):
            f = cache / f"{i:02d}.md"
            if f.exists() and f.stat().st_size > 50:
                continue
            todo.append((i, c, f))
        if todo:
            with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
                futs = {ex.submit(do, c, kind, i): f for i, c, f in todo}
                for fut in futs:
                    try:
                        txt = fut.result()
                    except Exception as e:
                        print(f"[fail] {e}", flush=True)
                        txt = ""
                    futs[fut].write_text(txt + "\n", encoding="utf-8")
                    print(f"[{kind}] part done: {futs[fut].name} ({len(txt)} chars)", flush=True)
        parts = [(cache / f"{i:02d}.md").read_text(encoding="utf-8").strip()
                 for i in range(1, total + 1)]
        return [p for p in parts if p]

    v1_parts = run_all("v1")
    v2_parts = run_all("v2")

    meta_lines = []
    if meta.get("source"):
        meta_lines.append(f"- 来源：{meta['source']}")
    if meta.get("link"):
        meta_lines.append(f"- 链接：{meta['link']}")
    if meta.get("speakers"):
        meta_lines.append(f"- 嘉宾/主播：{meta['speakers']}")
    if meta.get("published"):
        meta_lines.append(f"- 发布：{meta['published']}")
    if meta.get("duration"):
        meta_lines.append(f"- 时长：{meta['duration']}")
    meta_block = "\n".join(meta_lines)

    outline_md = "\n".join(
        f"| {o.get('ts') or '—'} | {o.get('title')} | {o.get('point')} |" for o in ov.get("outline", []))

    h1 = title
    head = f"""# {h1}

> 本期播客由逐字稿整理。语义分段完整版，保留全部观点与例子。
{meta_block}

## 内容概览

**主题**：{topic}

### 分节目录

| 时间 | 小节 | 内容 |
|---|---|---|
{outline_md}

### 核心概念

{conc_txt}

### 要点

{take_txt}

---

## 正文

"""
    v1 = head + "\n\n".join(v1_parts) + "\n"
    p1 = out / f"{h1}_笔记.md"
    p1.write_text(v1, encoding="utf-8")
    os.chmod(p1, 0o644)
    print(f"[save] {p1} ({len(v1)} chars)", flush=True)

    refine = strip_fence(call_llm(key, REFINE_PROMPT.replace("{topic}", topic)
                                  .replace("{outline}", outline_txt)
                                  .replace("{takeaways}", take_txt)
                                  .replace("{concepts}", conc_txt), 3000))
    insight = strip_fence(call_llm(key, INSIGHT_PROMPT.replace("{topic}", topic)
                                   .replace("{outline}", outline_txt)
                                   .replace("{takeaways}", take_txt)
                                   .replace("{concepts}", conc_txt), 5000))
    v2 = f"""# {h1}（V2 · 三段式）

{meta_block}

## 纯净精炼版

{refine}

## 原对话细节实录

""" + "\n\n".join(v2_parts) + f"""

## 核心思想 & 亮点总结

{insight}
"""
    p2 = out / f"{h1}_笔记V2.md"
    p2.write_text(v2, encoding="utf-8")
    os.chmod(p2, 0o644)
    print(f"[save] {p2} ({len(v2)} chars)", flush=True)
    print(json.dumps({"title": h1, "v1": str(p1), "v2": str(p2)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
