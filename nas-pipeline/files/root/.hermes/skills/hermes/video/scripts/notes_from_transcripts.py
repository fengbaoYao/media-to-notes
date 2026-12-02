#!/usr/bin/env python3.11
"""把逐字稿「分析全篇 → 生成可读性强的笔记」，输出到独立文件夹（不动原转写/原逐字稿）。

用法:
  python3.11 notes_from_transcripts.py \
      --src-dir  "/home/your-user/笔记/Ai和我的学习笔记/视频/深度学习合集" \
      --out      "/home/your-user/笔记/Ai和我的学习笔记/视频/深度学习合集_笔记版" \
      --episodes /root/.hermes/tmp/dl_collection/episodes.json \
      [--only 01,02] [--force] [--chunk-chars 6000] [--concurrency 3] [--model deepseek-v4-flash]

两遍生成：
  ① 概览（全篇一次性输入）：主题 / 分节大纲（带时间点）/ 关键概念 / 要点
  ② 分块重写：每块 ~6000 字，输出「补标点 + 语义分段 + 小标题 + 保留全部信息」的可读笔记
拼装：H1 + 元信息 + 内容概览 + 分节正文（段首保留 [mm:ss]）

要点：deepseek-v4-flash 需 thinking=disabled（否则 reasoning 吃光 max_tokens → 空响应）
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENV_FILE = '/root/.hermes/.env'
MAX_TOKENS_REWRITE = int(os.environ.get('NOTES_MAX_TOKENS', '8000'))
MAX_TOKENS_OVERVIEW = 3000

OVERVIEW_PROMPT = """下面是一节中文技术课的**完整逐字稿**（含 [mm:ss] 时间标记，标记是原文自带的分段点）。

请做全篇分析，只依据原文、不要臆造。输出一个 JSON 对象：
{
  "topic": "一句话概括这一节的主题",
  "outline": [{"ts": "该小节开始时原文出现过的 [mm:ss] 标记（只能取原文里出现过的值；无法确定就填 null）", "title": "该小节标题（6-14 字）", "point": "这一小节讲了什么（一句话）"}],
  "concepts": ["这一节出现的核心概念/术语（8-20 个，按重要性排序）"],
  "takeaways": ["3-6 条最值得记住的要点（每条一句话）"]
}
要求：outline 按时间顺序覆盖全篇，条数按内容多少自然决定（一般 4-10 条）。
不要输出解释，只输出 JSON。

逐字稿：
{payload}"""

REWRITE_PROMPT = """下面是一节课**逐字稿**的第 {part}/{total} 段（含 [mm:ss] 时间标记）。

请把它整理成**可读性强的中文课堂笔记**（Markdown 文本）：
1. 补全标点、按语义划分自然段（每段 2-6 句），让阅读流畅；
2. **必须保留原文的全部信息**：所有观点、例子、数字、代码名、公式读法、推演过程都不能丢，不要压缩成提纲、不要写成摘要；
3. 话题转换处可用 `### 小标题`（4-14 字）分隔；
4. 修正语音识别错误与专有名词（PyTorch、Transformer、Softmax、ReLU、Embedding、LSTM、QKV…）；
5. 不要写「这一段讲了」「接下来作者」之类的元话语，直接呈现内容；
6. 把 [mm:ss] 标记保留在对应自然段的段首（格式 `[mm:ss]`）。

本节主题参考：{topic}
本节大纲参考：{outline}

只输出整理后的 Markdown 正文，不要 JSON、不要代码块包裹、不要任何说明文字。

逐字稿片段：
{payload}"""


def load_env(path=ENV_FILE):
    env = {}
    try:
        for line in open(path, encoding='utf-8'):
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def call_llm(base, key, model, prompt, max_tokens, timeout=600, thinking=False):
    body = {
        'model': model,
        'messages': [{'role': 'user', 'content': prompt}],
        'temperature': 0.3,
        'max_tokens': max_tokens,
    }
    if not thinking:
        body['thinking'] = {'type': 'disabled'}
    req = urllib.request.Request(
        base.rstrip('/') + '/chat/completions',
        data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'},
        method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    ch = data['choices'][0]
    content = (ch.get('message') or {}).get('content') or ''
    if not content.strip():
        raise ValueError(f'空响应 (finish_reason={ch.get("finish_reason")})')
    if ch.get('finish_reason') == 'length':
        raise ValueError('输出被 max_tokens 截断')
    return content.strip()


def strip_fence(text):
    text = text.strip()
    text = re.sub(r'^```(?:markdown|md|json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return text.strip()


def snap_ts(ov, text):
    """把模型给的 outline 时间点对齐到原文真实存在的 [mm:ss] 标记（防模型自己编时间）。"""
    marks = []
    for m in re.finditer(r'\[(\d{2}):(\d{2})\]', text):
        marks.append(int(m.group(1)) * 60 + int(m.group(2)))
    marks = sorted(set(marks))
    if not marks:
        return ov
    for o in (ov.get('outline') or []):
        ts = str(o.get('ts') or '')
        m = re.match(r'^\[?(\d{1,2}):(\d{2})\]?$', ts.strip())
        if not m:
            o['ts'] = None
            continue
        sec = int(m.group(1)) * 60 + int(m.group(2))
        best = min(marks, key=lambda x: abs(x - sec))
        o['ts'] = f'[{best // 60:02d}:{best % 60:02d}]'
    return ov


def get_overview(base, key, model, text, title):
    prompt = OVERVIEW_PROMPT.replace('{payload}', f"《{title}》\n\n{text}")
    for attempt in range(1, 4):
        try:
            raw = strip_fence(call_llm(base, key, model, prompt, MAX_TOKENS_OVERVIEW))
            i, j = raw.find('{'), raw.rfind('}')
            obj = json.loads(raw[i:j + 1])
            return snap_ts(obj, text)
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError,
                ValueError, TimeoutError, OSError) as e:
            print(f'      [warn] 概览第{attempt}次失败: {str(e)[:90]}', flush=True)
            time.sleep(2 * attempt)
    return {}


def split_chunks(text, budget):
    """按 [mm:ss] 标记切分为 ~budget 字的块。"""
    parts = re.split(r'(?=\[\d{2}:\d{2}\])', text)
    chunks, cur, size = [], [], 0
    for p in parts:
        if cur and size + len(p) > budget:
            chunks.append(''.join(cur))
            cur, size = [], 0
        cur.append(p)
        size += len(p)
    if cur:
        chunks.append(''.join(cur))
    return chunks


def rewrite_chunk(base, key, model, chunk, part, total, topic, outline):
    prompt = (REWRITE_PROMPT
              .replace('{part}', str(part)).replace('{total}', str(total))
              .replace('{topic}', topic or '（未提供）')
              .replace('{outline}', outline or '（未提供）')
              .replace('{payload}', chunk))
    last = ''
    for attempt in range(1, 4):
        try:
            return strip_fence(call_llm(base, key, model, prompt, MAX_TOKENS_REWRITE))
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, TimeoutError, OSError) as e:
            last = str(e)[:90]
            print(f'      [warn] 第{part}块第{attempt}次失败: {last}', flush=True)
            time.sleep(2 * attempt)
    # 兜底：再小块拆分一次
    if len(chunk) > 3000:
        half = len(chunk) // 2
        cut = chunk.rfind('\n', 0, half) or half
        return (rewrite_chunk(base, key, model, chunk[:cut], part, total, topic, outline)
                + '\n\n' + rewrite_chunk(base, key, model, chunk[cut:], part, total, topic, outline))
    raise RuntimeError(f'块 {part} 重写失败: {last}')


def render_overview(ov):
    """把概览 dict 渲染成 Markdown 片段（不含 H1/元信息）。"""
    out = []
    if not ov:
        return out
    out += ['## 内容概览', '']
    if ov.get('topic'):
        out += [f"**主题**：{ov['topic']}", '']
    if ov.get('outline'):
        out += ['**结构**', '']
        for o in ov['outline']:
            ts = f"{o['ts']} " if o.get('ts') else ''
            out.append(f"- {ts}**{o.get('title', '')}**：{o.get('point', '')}")
        out.append('')
    if ov.get('concepts'):
        out += ['**核心概念**：' + '、'.join(ov['concepts']), '']
    if ov.get('takeaways'):
        out += ['**要点**', '']
        for t in ov['takeaways']:
            out.append(f"- {t}")
        out.append('')
    out += ['---', '']
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src-dir', required=True, help='逐字稿目录（上一步的 深度学习合集/）')
    ap.add_argument('--out', required=True, help='新的笔记目录')
    ap.add_argument('--episodes', default='/root/.hermes/tmp/dl_collection/episodes.json')
    ap.add_argument('--model', default=os.environ.get('NOTES_MODEL', 'deepseek-v4-flash'))
    ap.add_argument('--only', default='')
    ap.add_argument('--overview-only', action='store_true',
                    help='只重算「内容概览」并替换（正文保持不动）')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--chunk-chars', type=int, default=int(os.environ.get('NOTES_CHUNK_CHARS', '6000')))
    ap.add_argument('--concurrency', type=int, default=int(os.environ.get('NOTES_CONCURRENCY', '3')))
    args = ap.parse_args()
    os.umask(0o022)

    env = load_env()
    key = os.environ.get('DEEPSEEK_API_KEY') or env.get('DEEPSEEK_API_KEY')
    base = os.environ.get('DEEPSEEK_BASE_URL') or env.get('DEEPSEEK_BASE_URL') or 'https://api.deepseek.com'
    if not key:
        print('✗ 找不到 DEEPSEEK_API_KEY')
        return 2

    src, out = Path(args.src_dir), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o755)
    meta_all = json.load(open(args.episodes, encoding='utf-8'))
    eps_meta = {int(e['idx']): e for e in meta_all['episodes']}
    coll = meta_all.get('name', '')

    if args.overview_only:
        n = 0
        for f in sorted(src.glob('*.md')):
            m = re.match(r'^(\d{2})_', f.name)
            if not m or f.name.startswith('00_'):
                continue
            idx = int(m.group(1))
            target = out / f.name
            if not target.exists():
                continue
            raw_src = f.read_text(encoding='utf-8')
            text = raw_src.split('---', 1)[1].strip() if '---' in raw_src else raw_src
            text = re.sub(r'\*\*(\[\d{2}:\d{2}\])\*\*', r'\1', text)
            text = re.sub(r'\n{3,}', '\n\n', text)
            ep = eps_meta.get(idx, {})
            title = re.sub(r'\s+', ' ', ep.get('title') or f.stem)
            ov = get_overview(base, key, args.model, text, title)
            cur = target.read_text(encoding='utf-8')
            if '## 正文' not in cur or '\n---\n' not in cur:
                continue
            prefix = cur.split('\n---\n', 1)[0]
            body = cur.split('## 正文', 1)[1]
            doc = prefix + '\n\n---\n\n' + '\n'.join(render_overview(ov)) + '\n## 正文' + body
            target.write_text(doc, encoding='utf-8')
            os.chmod(target, 0o644)
            n += 1
            print(f'  [{idx:02d}] 概览刷新：{ov.get("topic", "(失败)")[:46]}', flush=True)
        print(f'✓ 概览刷新 {n} 篇', flush=True)
        return 0

    only = {int(x) for x in args.only.split(',') if x.strip()} if args.only else None
    todo = []
    for f in sorted(src.glob('*.md')):
        m = re.match(r'^(\d{2})_', f.name)
        if not m or f.name.startswith('00_'):
            continue
        idx = int(m.group(1))
        if only and idx not in only:
            continue
        target = out / f.name
        if target.exists() and target.stat().st_size > 500 and not args.force:
            continue
        todo.append((idx, f, target))

    print(f'待生成 {len(todo)} 篇（{src} → {out}）', flush=True)
    for idx, f, target in todo:
        md = f.read_text(encoding='utf-8')
        body = md.split('---', 1)[1].strip() if '---' in md else md
        text = re.sub(r'\*\*(\[\d{2}:\d{2}\])\*\*', r'\1', body)   # 去掉粗体，保留标记
        text = re.sub(r'\n{3,}', '\n\n', text)
        ep = eps_meta.get(idx, {})
        title = re.sub(r'\s+', ' ', ep.get('title') or f.stem)
        t0 = time.time()
        chunks = split_chunks(text, args.chunk_chars)
        print(f'  [{idx:02d}] {title[:36]} 正文 {len(text)} 字 → {len(chunks)} 块', flush=True)

        ov = get_overview(base, key, args.model, text, title)
        outline_txt = '；'.join(f"{o.get('ts','')} {o.get('title','')}" for o in (ov.get('outline') or []))
        print(f'        概览: {ov.get("topic","(失败)")[:50]} ｜ 大纲 {len(ov.get("outline") or [])} 节', flush=True)

        results = [None] * len(chunks)
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futs = {pool.submit(rewrite_chunk, base, key, args.model, ch, i + 1, len(chunks),
                                ov.get('topic', ''), outline_txt): i
                    for i, ch in enumerate(chunks)}
            for fu in futs:
                pass
            for fu, i in futs.items():
                try:
                    results[i] = fu.result()
                    print(f'        块 {i + 1}/{len(chunks)} 完成（{time.time() - t0:.0f}s）', flush=True)
                except Exception as e:  # noqa: BLE001
                    print(f'        块 {i + 1} 失败: {str(e)[:80]}，回退原文', flush=True)
                    results[i] = chunks[i]

        # 拼装
        short = title if len(title) <= 60 else title[:60].rstrip('、，, (（') + '…'
        head = [f"# {idx:02d} {short}", '']
        head.append(f"> 合集：{coll}（共 {len(eps_meta)} 集） ｜ 本集：{idx}/{len(eps_meta)} ｜ 时长 "
                    f"{int((ep.get('duration') or 0) // 60)} 分钟")
        if ep.get('url'):
            head.append(f"> 来源：{ep['url']}")
        head.append(f"> 整理：Whisper medium 逐字稿 → {args.model} 全篇分析 + 分节重写（保留全部信息，仅补标点/分段/小标题）")
        head += ['', '---', '']
        head += render_overview(ov)
        head.append('## 正文')
        head.append('')
        doc = '\n'.join(head) + '\n\n'.join(r for r in results if r) + '\n'
        target.write_text(doc, encoding='utf-8')
        os.chmod(target, 0o644)
        print(f'        ✓ {target.name}（{len(doc)} 字，{time.time() - t0:.0f}s）', flush=True)

    # 索引
    files = sorted(x.name for x in out.glob('*.md') if not x.name.startswith('00_'))
    lines = [f"# {coll} — 可读笔记版目录（{len(files)}/{len(eps_meta)} 集）", '',
             f"> 基于逐字稿全文分析重写：补标点、分段、加小标题，保留全部信息（非摘要）｜ 模型：{args.model}", '']
    for fn in files:
        i = int(fn[:2])
        e = eps_meta.get(i, {})
        lines.append(f"- [{fn[:-3]}]({fn}) — {(e.get('duration') or 0) // 60} 分钟")
    (out / '00_课程目录.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    os.chmod(out / '00_课程目录.md', 0o644)
    print(f'✓ 索引：{len(files)}/{len(eps_meta)} → {out}/00_课程目录.md', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
