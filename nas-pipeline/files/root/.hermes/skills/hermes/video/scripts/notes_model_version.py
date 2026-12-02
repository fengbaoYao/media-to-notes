#!/usr/bin/env python3.11
"""「模型整理版」笔记：按原视频讲解顺序重写知识，保留全部知识点，并把原视频截图插到对应位置。

用法:
  python3.11 notes_model_version.py \
    --transcript "<逐字稿版 md 路径>" \
    --frames-dir /root/.hermes/tmp/ep05_slides2 \
    --captions   /root/.hermes/tmp/ep05_captions.json        # 可选：帧号→画面描述（有则更准） \
    --out "/home/.../视频/深度学习合集_模型整理版" \
    --attachments-name attachments \
    --meta /root/.hermes/tmp/ep05_meta.json \
    [--web-images /root/.hermes/tmp/ep05_web.json] \
    [--model deepseek-v4-flash] [--concurrency 3] [--force]

流程：
  ① 规划：读全文逐字稿 + 帧清单 → 输出分节计划（标题/时间范围/该节配图/知识点），**节次顺序＝原视频讲解顺序**
  ② 分节重写：每节把对应逐字稿片段 + 配图 → 可读正文（知识点不遗漏，可总结/扩展，扩展用 > 扩展： 标注）
  ③ 拼装：H1 + 元信息 + 讲解导览 + 分节正文 + 延伸图示 + 名词速查；图片复制到 <out>/<attachments-name>/

要点：deepseek-v4-flash 需 thinking=disabled
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENV_FILE = '/root/.hermes/.env'
MAX_TOKENS_PLAN = 4000
MAX_TOKENS_BODY = 8000

PLAN_PROMPT = """下面是一节中文技术课的**完整逐字稿**（含 [mm:ss] 时间标记）和**从原视频抽出的幻灯片截图清单**。

请设计这一节笔记的**分节计划**，要求：
- 分节顺序必须**严格跟随原视频的讲解顺序**，不要重排、不要按你自己的逻辑重组；
- 覆盖全篇，不要遗漏任何知识点；
- 每节指定 1-3 张最相关的截图（只能从清单里选，按时间就近原则）。

输出 JSON：
{
  "sections": [
    {"title": "小节标题（8-16 字）", "ts_start": "mm:ss", "ts_end": "mm:ss",
     "frames": [帧序号...], "points": ["该节必须讲到的知识点（3-8 条）"]}
  ],
  "glossary": [{"term": "术语", "desc": "一句话解释"}]
}
glossary 收录本节出现的核心术语（10-20 个）。
只输出 JSON，不要解释。

【截图清单】
{frames}

【逐字稿】
{payload}"""

BODY_PROMPT = """你在为一段中文技术课视频写**课堂笔记正文**（Markdown）。请只输出本节正文，不要标题编号、不要解释说明。

本节标题：{title}
本节对应原视频时间段：{ts_start} ~ {ts_end}
本节必须覆盖的知识点：{points}

写作要求：
1. **知识点不能遗漏**：把下面这段逐字稿里讲到的概念、公式、例子、数字、类比、结论全部写进来；
2. 顺序必须和原视频讲解顺序一致（逐字稿就是按顺序给的）；
3. 可以**总结提炼**（把口语整理成书面语），也可以**适度扩展**（补充背景、公式含义、易错点、记忆技巧）——
   凡是原视频里没有、由你补充的内容，必须单独成段并用行首 `> **扩展**：` 标出，不能混进正文叙述；
4. 在合适的位置插入配图（本节可选用的图见下），格式严格如下，独立成行：

！[图｜原视频截图 @mm:ss]({attach}/文件名.jpg)

   （把上面的全角！改成半角 ! —— 这里为了说明用的是全角）
   图后紧跟一行斜体图注：`*图N：一句话说明这张图在讲什么*`；图注里的时间要和文件名一致；
5. 术语用规范写法（PyTorch、ReLU、Softmax、梯度、偏导、损失函数、反向传播、计算图…）；
6. 不要写「老师讲到」「本段内容」这类元话语；
7. **只写本节时间段内的内容**，不要复述其他小节已经讲过的内容（相邻小节由别人写）。

本节可用的截图（帧号 / 时间 / 文件 / 画面内容）：
{frames}

本节逐字稿片段：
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


def call_llm(base, key, model, prompt, max_tokens, timeout=600, thinking=False, temp=0.3):
    body = {'model': model, 'messages': [{'role': 'user', 'content': prompt}],
            'temperature': temp, 'max_tokens': max_tokens}
    if not thinking:
        body['thinking'] = {'type': 'disabled'}
    req = urllib.request.Request(
        base.rstrip('/') + '/chat/completions',
        data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'},
        method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    ch = d['choices'][0]
    c = (ch.get('message') or {}).get('content') or ''
    if not c.strip():
        raise ValueError(f'空响应 (finish_reason={ch.get("finish_reason")})')
    if ch.get('finish_reason') == 'length':
        raise ValueError('输出被截断')
    return c.strip()


def strip_fence(t):
    t = t.strip()
    t = re.sub(r'^```(?:markdown|md|json)?\s*', '', t)
    t = re.sub(r'\s*```$', '', t)
    return t.strip()


def ts_to_sec(s):
    m = re.match(r'^\s*\[?(\d{1,2}):(\d{2})\]?\s*$', str(s or ''))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def slice_by_ts(text, a, b):
    """按 [mm:ss] 标记切出 [a, b) 的片段（半开区间，避免相邻小节重复同一句）。"""
    parts = re.split(r'(?=\[\d{2}:\d{2}\])', text)
    out, cur = [], None
    for p in parts:
        m = re.match(r'\[(\d{2}):(\d{2})\]', p)
        if m:
            cur = int(m.group(1)) * 60 + int(m.group(2))
        if cur is None:
            continue
        if a is not None and cur < a:
            continue
        if b is not None and cur >= b:
            continue
        out.append(p)
    return ''.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--transcript', required=True)
    ap.add_argument('--frames-dir', required=True)
    ap.add_argument('--captions', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--attachments-name', default='attachments')
    ap.add_argument('--meta', required=True, help='JSON：title/idx/total/duration/url/collection')
    ap.add_argument('--web-images', default='', help='JSON 列表：[{file, source_path, caption, credit}]')
    ap.add_argument('--model', default=os.environ.get('MODEL_NOTES_MODEL', 'deepseek-v4-flash'))
    ap.add_argument('--concurrency', type=int, default=3)
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    os.umask(0o022)

    env = load_env()
    key = os.environ.get('DEEPSEEK_API_KEY') or env.get('DEEPSEEK_API_KEY')
    base = os.environ.get('DEEPSEEK_BASE_URL') or env.get('DEEPSEEK_BASE_URL') or 'https://api.deepseek.com'

    meta = json.load(open(args.meta, encoding='utf-8'))
    out = Path(args.out)
    att = out / args.attachments_name
    out.mkdir(parents=True, exist_ok=True)
    att.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o755); os.chmod(att, 0o755)

    target = out / meta['filename']
    if target.exists() and target.stat().st_size > 800 and not args.force:
        print('已存在，跳过', target.name)
        return 0

    # 图片就位
    fdir = Path(args.frames_dir)
    idx = json.load(open(fdir / 'frames_index.json', encoding='utf-8'))
    caps = json.load(open(args.captions, encoding='utf-8')) if args.captions and os.path.exists(args.captions) else {}
    for r in idx:
        src = fdir / r['file']
        if src.exists():
            shutil.copy2(src, att / r['file'])
            os.chmod(att / r['file'], 0o644)
    web = json.load(open(args.web_images, encoding='utf-8')) if args.web_images and os.path.exists(args.web_images) else []
    for w in web:
        sp = Path(w['source_path'])
        if sp.exists():
            shutil.copy2(sp, att / w['file'])
            os.chmod(att / w['file'], 0o644)

    md = Path(args.transcript).read_text(encoding='utf-8')
    body = md.split('---', 1)[1].strip() if '---' in md else md
    text = re.sub(r'\*\*(\[\d{2}:\d{2}\])\*\*', r'\1', body)
    text = re.sub(r'\n{3,}', '\n\n', text)

    frames_lines = []
    for r in idx:
        c = caps.get(str(r['idx']), '')
        frames_lines.append(f"#{r['idx']:02d} {r['time'][:2]}:{r['time'][2:]} {r['file']}" + (f" —— {c}" if c else ''))
    frames_txt = '\n'.join(frames_lines)

    print(f"[{meta['idx']:02d}] 规划中…（逐字稿 {len(text)} 字，截图 {len(idx)} 张）", flush=True)
    plan = None
    for attempt in range(1, 4):
        try:
            raw = strip_fence(call_llm(base, key, args.model,
                                       PLAN_PROMPT.replace('{frames}', frames_txt).replace('{payload}', text),
                                       MAX_TOKENS_PLAN))
            i, j = raw.find('{'), raw.rfind('}')
            plan = json.loads(raw[i:j + 1])
            break
        except Exception as e:  # noqa: BLE001
            print(f'    [warn] 规划第{attempt}次失败: {str(e)[:90]}', flush=True)
            time.sleep(2 * attempt)
    if not plan or not plan.get('sections'):
        print('✗ 规划失败'); return 1
    secs = plan['sections']
    print(f"    分节 {len(secs)} 节: " + ' / '.join(s['title'] for s in secs)[:150], flush=True)

    def do_section(i_s):
        i, s = i_s
        a, b = ts_to_sec(s.get('ts_start')), ts_to_sec(s.get('ts_end'))
        chunk = slice_by_ts(text, a, b)
        fr = [r for r in idx if r['idx'] in (s.get('frames') or [])]
        fr_lines = '\n'.join(f"#{r['idx']:02d} {r['time'][:2]}:{r['time'][2:]} {r['file']}"
                             + (f" —— {caps.get(str(r['idx']), '')}" if caps.get(str(r['idx'])) else '')
                             for r in fr)
        prompt = (BODY_PROMPT
                  .replace('{title}', s['title'])
                  .replace('{ts_start}', s.get('ts_start', '') or '')
                  .replace('{ts_end}', s.get('ts_end', '') or '')
                  .replace('{points}', '；'.join(s.get('points') or []))
                  .replace('{attach}', args.attachments_name)
                  .replace('{frames}', fr_lines or '（本节无配图）')
                  .replace('{payload}', chunk))
        # 说明：prompt 里示范用的全角「！[」需要换回半角，避免模型照抄
        prompt = prompt.replace('！[图｜', '![图｜')
        for attempt in range(1, 4):
            try:
                return i, strip_fence(call_llm(base, key, args.model, prompt, MAX_TOKENS_BODY))
            except Exception as e:  # noqa: BLE001
                print(f'    [warn] 第{i+1}节第{attempt}次失败: {str(e)[:80]}', flush=True)
                time.sleep(2 * attempt)
        return i, ''

    t0 = time.time()
    bodies = [None] * len(secs)
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        for i, txt in pool.map(do_section, list(enumerate(secs))):
            bodies[i] = txt
            print(f'    节 {i+1}/{len(secs)} 完成（{time.time()-t0:.0f}s）', flush=True)

    # 拼装
    doc = [f"# {meta['idx']:02d} {meta['title']}", '']
    doc.append(f"> 合集：{meta.get('collection','')}（共 {meta.get('total','?')} 集） ｜ 本集：{meta['idx']}/{meta.get('total','?')} ｜ 时长 "
               f"{int((meta.get('duration') or 0)//60)} 分钟")
    if meta.get('url'):
        doc.append(f"> 来源：{meta['url']}")
    doc.append(f"> 整理：Whisper medium 逐字稿 → {args.model} 按原讲解顺序重整 + 配图（原视频截图 {len(idx)} 张"
               + (f"，网络图片 {len(web)} 张" if web else "") + "）")
    doc.append("> 说明：知识点不遗漏；顺序与原视频一致；`> **扩展**：` 段落为模型补充的背景/延伸，非原视频内容。")
    doc += ['', '## 讲解导览', '']
    for i, s in enumerate(secs, 1):
        doc.append(f"{i}. 【{s.get('ts_start','')}】{s['title']}")
    doc += ['', '---', '']
    for i, s in enumerate(secs):
        doc += [f"## {i + 1}. {s['title']}", '']
        doc.append(bodies[i] or '（本节生成失败，可重跑）')
        doc += ['', '']
    if web:
        doc += ['---', '', '## 延伸图示', '']
        for w in web:
            doc += [f"![{w.get('caption','')}]({args.attachments_name}/{w['file']})", '',
                    f"*{w.get('caption','')}*", '']
            if w.get('credit'):
                doc += [f"> 图片来源：{w['credit']}", '']
    if plan.get('glossary'):
        doc += ['---', '', '## 名词速查', '']
        for g in plan['glossary']:
            doc.append(f"- **{g.get('term','')}**：{g.get('desc','')}")
        doc.append('')

    doc_txt = '\n'.join(doc)
    # 图注编号统一成全文连续编号（模型会每节从「图1」重新开始）
    counter = [0]

    def _renum(_m):
        counter[0] += 1
        return f'*图{counter[0]}：'

    doc_txt = re.sub(r'\*图\s*\d+\s*：', _renum, doc_txt)
    target.write_text(doc_txt + '\n', encoding='utf-8')
    os.chmod(target, 0o644)
    print(f"✓ {target.name}（{len(''.join(doc))} 字，{time.time()-t0:.0f}s）", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
