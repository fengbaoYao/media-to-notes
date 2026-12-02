#!/usr/bin/env python3.11
"""用 LLM 纠正 Whisper 逐字稿（只纠错、不总结、不改写），输出课程顺序的转写文档。

用法:
  python3.11 correct_transcripts.py \
      --transcript-dir <转写工作区目录> \
      --out <输出目录> \
      [--episodes <episodes.json>] \
      [--model deepseek-v4-flash] \
      [--only 01,02,05] \
      [--force]

输入：<transcript-dir>/<集名>/<集名>_转写.json（transcribe_nas.py 的产物）
输出：<out>/NN_标题.md（逐字稿，带 [mm:ss] 段落时间戳）
      <out>/00_课程目录.md（按集号排序的索引）
幂等：已存在且非空的 .md 会跳过（--force 覆盖）。

纠错原则（写死在 prompt 里）：同音字/术语/英文大小写/标点；不删减、不增补、不总结；听不清标 [听不清]。

2026-10-12 修的两个坑（首跑 35 集时踩到）：
  1) chunk 传的是 segment dict，payload 拼成了 dict repr → 必须取 s['text']
  2) 模型偶尔返回被 max_tokens 截断的 JSON / 空内容 → 解析失败时把 chunk 一分为二递归重试，
     仍失败才保留原文；绝不把非字符串混进结果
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
CHUNK_CHARS = int(os.environ.get('CORRECT_CHUNK_CHARS', '2500'))
MAX_LINES = int(os.environ.get('CORRECT_MAX_LINES', '60'))
CONCURRENCY = int(os.environ.get('CORRECT_CONCURRENCY', '3'))
MAX_RETRIES = 3
MAX_TOKENS = int(os.environ.get('CORRECT_MAX_TOKENS', '8000'))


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


PROMPT = """你是中文技术讲座逐字稿的校对员。下面是语音识别（ASR）的原始片段，每行格式为「序号|文本」。

只做纠错，不要改写、不要总结、不要增删任何信息：
1) 修正同音字/近音字错误（如「提督下降」→「梯度下降」，「排套式」→「PyTorch」，「卷基层」→「卷积层」）；
2) 修正专业术语与英文词的大小写与拼写（PyTorch、NumPy、ReLU、Sigmoid、Adam、Transformer、Attention、Softmax、BatchNorm、Embedding、LSTM、GRU、GPT、ResNet、Dropout、MiniConda…）；
3) 补全标点与断句，把明显的数值/公式读法写成正常写法（如「三点一四」→「3.14」）；
4) 口语碎句可以合并成通顺的句子，但信息量必须完全一致——不得删除内容、不得添加原话没有的内容、不得解释；
5) 确实听不清、无法判断原意的，保留原样并在该行末尾加 [听不清]。

输出必须是一个 JSON 对象：{"lines": ["修正后第1行", "修正后第2行", ...]}
要求：lines 的数量与顺序和输入完全一致（一一对应，不要把多行合并成一行、不要拆分）。不要输出任何解释性文字。

输入片段：
{payload}"""


def call_llm(base, key, model, payload, timeout=300):
    body = {
        'model': model,
        'messages': [{'role': 'user', 'content': PROMPT.replace('{payload}', payload)}],
        'temperature': 0,
        'max_tokens': MAX_TOKENS,
        'response_format': {'type': 'json_object'},
    }
    # deepseek-v4-flash 是「思考型」模型：默认会先吐一大段 reasoning，
    # 批量纠错这种机械任务极易把 max_tokens 吃光 → content 为空（finish_reason=length）。
    # 关掉思考（实测同样质量、token 减半、不再截断）。
    if os.environ.get('CORRECT_THINKING', '0') not in ('1', 'true', 'yes'):
        body['thinking'] = {'type': 'disabled'}
    req = urllib.request.Request(
        base.rstrip('/') + '/chat/completions',
        data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'},
        method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    msg = data['choices'][0]['message']
    content = msg.get('content') or ''
    if not content.strip():
        raise ValueError(f'空响应 (finish_reason={data["choices"][0].get("finish_reason")})')
    return content


def strip_json_fence(text):
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return text.strip()


def parse_lines(content, expect):
    """尽力从模型输出里取出 expect 行文本；返回 list[str] 或 None。"""
    content = strip_json_fence(content)
    # 1) 标准 JSON
    try:
        obj = json.loads(content)
        if isinstance(obj, dict):
            for k in ('lines', 'result', 'texts', 'data'):
                v = obj.get(k)
                if isinstance(v, list):
                    out = [str(x).strip() for x in v]
                    return out
        if isinstance(obj, list):
            return [str(x).strip() for x in obj]
    except json.JSONDecodeError:
        pass
    # 2) 被截断/多段包裹：截取第一个 { 到最后一个 } 再试
    i, j = content.find('{'), content.rfind('}')
    if i >= 0 and j > i:
        try:
            obj = json.loads(content[i:j + 1])
            v = obj.get('lines') if isinstance(obj, dict) else None
            if isinstance(v, list):
                return [str(x).strip() for x in v]
        except json.JSONDecodeError:
            pass
    # 3) 裸行回退：按行切，去掉「序号|」前缀
    lines = [l for l in content.splitlines() if l.strip()]
    lines = [re.sub(r'^\s*["\']?\d+\s*[|｜]\s*', '', l).strip().strip('",') for l in lines]
    lines = [re.sub(r'\[$|^\]$', '', l).strip() for l in lines]
    if len(lines) >= max(1, int(expect * 0.8)):
        return lines
    return None


def correct_chunk(segs, base, key, model, depth=0, verbose=True):
    """返回与 segs 等长的修正文本列表（永远是 str）。失败则对半拆分，最终保留原文。"""
    texts = [s['text'] for s in segs]
    payload = '\n'.join(f'{i + 1}|{t}' for i, t in enumerate(texts))

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            content = call_llm(base, key, model, payload)
            out = parse_lines(content, len(texts))
            if out is None:
                raise ValueError('解析不出行')
            out = [re.sub(r'^\s*\d+\s*[|｜]\s*', '', x) for x in out]
            if len(out) == len(texts):
                return out
            if len(out) > len(texts):
                return out[:len(texts)]
            # 少了几行：把缺的补原文，保证一一对应
            if verbose:
                print(f'      [warn] 行数少 {len(texts) - len(out)}，缺的保留原文', flush=True)
            return out + texts[len(out):]
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError,
                ValueError, KeyError, TimeoutError, OSError) as e:
            if verbose:
                print(f'      [warn] 第{attempt}次失败: {str(e)[:100]}', flush=True)
            time.sleep(2 * attempt)

    # 还是失败：拆半递归（小到 6 行就不再拆）
    if len(segs) > 6 and depth < 4:
        mid = len(segs) // 2
        if verbose:
            print(f'      [split] 拆成 {mid}+{len(segs) - mid} 行重试', flush=True)
        return (correct_chunk(segs[:mid], base, key, model, depth + 1, verbose)
                + correct_chunk(segs[mid:], base, key, model, depth + 1, verbose))
    return texts


def chunk_segs(segs, budget=CHUNK_CHARS, max_lines=MAX_LINES):
    cur, size = [], 0
    for it in segs:
        t = it['text']
        if cur and (size + len(t) > budget or len(cur) >= max_lines):
            yield cur
            cur, size = [], 0
        cur.append(it)
        size += len(t)
    if cur:
        yield cur


def fmt_ts(sec):
    sec = int(sec)
    return (f'{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}' if sec >= 3600
            else f'{sec // 60:02d}:{sec % 60:02d}')


def build_md(ep, corrected, meta):
    title = re.sub(r'\s+', ' ', (ep.get('title') or '').strip())
    if len(title) > 60:
        title = title[:60].rstrip('、，, ') + '…'
    lines = [f"# {ep['idx']:02d} {title}", '']
    lines.append(f"> 合集：{meta['name']}（共 {meta['total']} 集） ｜ 本集：{ep['idx']}/{meta['total']} ｜ 时长 {fmt_ts(ep['duration'])}")
    if ep.get('url'):
        lines.append(f"> 来源：{ep['url']}")
    lines.append(f"> 转写：Whisper {meta.get('whisper', 'medium')} ｜ 纠错：{meta.get('model', '')}")
    lines.append('> 说明：本文为逐字稿（保留原文），仅由模型纠正识别错误，未做总结或改写。')
    lines += ['', '---', '']
    buf, start = [], None
    for seg, text in zip(ep['segments'], corrected):
        if start is None:
            start = seg['start']
        buf.append(str(text))
        if seg['end'] - start >= 120:
            lines.append(f'**[{fmt_ts(start)}]** ' + ''.join(buf).strip())
            lines.append('')
            buf, start = [], None
    if buf:
        lines.append(f'**[{fmt_ts(start)}]** ' + ''.join(buf).strip())
        lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--transcript-dir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--episodes', default='/root/.hermes/tmp/dl_collection/episodes.json')
    ap.add_argument('--model', default=os.environ.get('CORRECT_MODEL', 'deepseek-v4-flash'))
    ap.add_argument('--only', default='')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    os.umask(0o022)

    env = load_env()
    key = os.environ.get('DEEPSEEK_API_KEY') or env.get('DEEPSEEK_API_KEY')
    base = os.environ.get('DEEPSEEK_BASE_URL') or env.get('DEEPSEEK_BASE_URL') or 'https://api.deepseek.com'
    if not key:
        print('✗ 找不到 DEEPSEEK_API_KEY')
        return 2

    meta_all = json.load(open(args.episodes, encoding='utf-8'))
    eps_meta = {int(e['idx']): e for e in meta_all['episodes']}
    meta = {'name': meta_all.get('name', ''), 'total': len(eps_meta),
            'model': args.model, 'whisper': os.environ.get('WHISPER_MODEL', 'medium')}

    tdir = Path(args.transcript_dir)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o755)

    only = {int(x) for x in args.only.split(',') if x.strip()} if args.only else None
    todo = []
    for d in sorted(tdir.iterdir()):
        if not d.is_dir():
            continue
        m = re.match(r'^(\d{2,3})_', d.name)
        if not m:
            continue
        idx = int(m.group(1))
        if only and idx not in only:
            continue
        j = d / f'{d.name}_转写.json'
        if not j.exists():
            continue
        target = out / f'{d.name}.md'
        if target.exists() and target.stat().st_size > 200 and not args.force:
            continue
        todo.append((idx, d, j, target))

    print(f'待纠错 {len(todo)} 篇（输出 → {out}）', flush=True)
    for idx, d, j, target in todo:
        segs = json.load(open(j, encoding='utf-8'))
        ep = dict(eps_meta.get(idx, {'idx': idx, 'title': d.name, 'duration': 0, 'url': ''}))
        ep['segments'] = segs
        ep['idx'] = idx
        chunks = list(chunk_segs(segs))
        print(f'  [{idx:02d}] {ep["title"][:40]} 段={len(segs)} 批={len(chunks)}', flush=True)
        corrected, t0 = [], time.time()
        done_n = 0
        with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
            for part in pool.map(lambda ch: correct_chunk(ch, base, key, args.model), chunks):
                corrected.extend(part)
                done_n += 1
                print(f'        批 {done_n}/{len(chunks)} 完成（累计 {time.time() - t0:.0f}s）', flush=True)
        assert all(isinstance(x, str) for x in corrected), '纠正结果出现非字符串'
        md = build_md(ep, corrected, meta)
        target.write_text(md, encoding='utf-8')
        os.chmod(target, 0o644)
        print(f'        ✓ {target.name} ({len(md)} 字, {time.time() - t0:.0f}s)', flush=True)

    files = sorted(f for f in os.listdir(out)
                   if re.match(r'^\d{2,3}_.*\.md$', f) and not f.startswith('00_'))
    lines = [f"# {meta['name']} — 转写文档目录（{len(files)}/{meta['total']} 集）", '',
             f"> 逐字稿（保留原文 + 模型纠错）｜ Whisper {meta['whisper']} + {meta['model']} 纠错", '']
    for f in files:
        mm = re.match(r'^(\d+)_', f)
        idx = int(mm.group(1)) if mm else 0
        e = eps_meta.get(idx, {})
        dur = (e.get('duration') or 0)
        lines.append(f"- [{f[mm.end():-3]}]({f}) — {dur // 60} 分钟")
    (out / '00_课程目录.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    os.chmod(out / '00_课程目录.md', 0o644)
    print(f'✓ 索引已更新：{len(files)}/{meta["total"]} 集 → {out}/00_课程目录.md', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
