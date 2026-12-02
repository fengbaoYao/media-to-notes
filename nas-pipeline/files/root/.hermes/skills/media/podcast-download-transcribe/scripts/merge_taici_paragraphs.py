#!/usr/bin/env python3.11
# -*- coding: utf-8 -*-
"""把 Whisper 细碎转写（_台词.md）合并成自然段落的可读「原文」。

为什么需要它
------------
Whisper 中文输出**不带标点**，且按语音停顿切得很碎（实测抖音 26 分钟视频 =
1098 段，每段 2-3 个词）。直接看极难读，但用户说「保留原文 / 不用总结」时又
**不允许改写文字**。本脚本只做「并段」这一件事：

  相邻段起始时间间隔 >= GAP 秒，或 当前段累计字数 >= MAX_CHARS  → 另起一段

每段保留其起始 **[MM:SS]** 时间戳，**文字一字不改、不补标点、不删减**。

和 `make_plain_transcript.py` 的区别
------------------------------------
- `make_plain_transcript.py`：吃 `_转写.json`，按固定 ~90s 时间窗口切块（适合播客长音频）。
- 本脚本：吃 `_台词.md`（video skill 转写流程的产物），按**语音停顿间隔**自适应切段
  （适合抖音/短视频这类口语节奏，段落更贴合语义）。两者都是纯原文交付，可任选。

用法
----
  python3.11 merge_taici_paragraphs.py "<_台词.md 绝对路径>"
  python3.11 merge_taici_paragraphs.py "<视频转写工作区/某视频目录>"      # 自动找 *_台词.md
  python3.11 merge_taici_paragraphs.py "<_台词.md>" "<输出.md>"           # 指定输出
  # 调参：--gap 3 --max-chars 260
默认输出：与 `_台词.md` 同目录的 `<去掉 _台词 的短名>_原文.md`
退出码：0 成功；1 参数/输入/解析错误
"""
import argparse
import glob
import os
import re
import sys

DEFAULT_GAP = 3          # 相邻段起始时间差 >= 该秒数 → 另起段
DEFAULT_MAX_CHARS = 260  # 单段累计字数 >= 该值 → 另起段
TS_RE = re.compile(r"^\*\*\[(\d{1,2}:\d{2}(?::\d{2})?)\]\*\*\s*(.*)$")


def to_sec(ts: str) -> int:
    parts = [int(x) for x in ts.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def find_input(path: str) -> str:
    if os.path.isdir(path):
        hits = sorted(glob.glob(os.path.join(path, "*_台词.md")))
        if not hits:
            sys.exit(f"[ERR] 目录里没有 *_台词.md: {path}")
        return hits[0]
    if not os.path.isfile(path):
        sys.exit(f"[ERR] 找不到文件: {path}")
    return path


def parse_segments(text: str):
    segs = []
    for ln in text.splitlines():
        m = TS_RE.match(ln.strip())
        if m:
            segs.append((m.group(1), m.group(2).strip()))
    return segs


def merge(segs, gap=DEFAULT_GAP, max_chars=DEFAULT_MAX_CHARS):
    paras, cur_ts, cur_last, cur_txt = [], None, None, []
    for ts, txt in segs:
        s = to_sec(ts)
        if cur_ts is None:
            cur_ts, cur_last, cur_txt = ts, s, [txt]
            continue
        if (s - cur_last) >= gap or sum(len(x) for x in cur_txt) >= max_chars:
            paras.append((cur_ts, "".join(cur_txt)))
            cur_ts, cur_txt = ts, [txt]
        else:
            cur_txt.append(txt)
        cur_last = s
    if cur_txt:
        paras.append((cur_ts, "".join(cur_txt)))
    return paras


def default_output(src: str) -> str:
    base = os.path.basename(src)
    stem = base[:-len("_台词.md")] if base.endswith("_台词.md") else os.path.splitext(base)[0]
    return os.path.join(os.path.dirname(src), f"{stem}_原文.md")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="_台词.md 路径，或包含它的视频目录")
    ap.add_argument("output", nargs="?", default=None)
    ap.add_argument("--gap", type=int, default=DEFAULT_GAP)
    ap.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS)
    ap.add_argument("--title", default=None, help="H1 标题（默认取 _台词.md 第一行）")
    ap.add_argument("--meta", action="append", default=[], help="附加 > 元信息行，可多次")
    a = ap.parse_args()

    src = find_input(a.input)
    raw = open(src, encoding="utf-8", errors="replace").read()
    lines = raw.splitlines()
    title = a.title if a.title is not None else (lines[0].lstrip("# ").strip() if lines else "转写原文")
    if a.meta:
        metas = a.meta
    else:
        metas = [ln.lstrip("> ").strip() for ln in lines[:6] if ln.startswith(">")]

    segs = parse_segments(raw)
    if not segs:
        sys.exit(f"[ERR] 未解析到任何 **[mm:ss]** 段落: {src}")
    paras = merge(segs, a.gap, a.max_chars)

    out = [f"# {title}"]
    out += [f"> {m}" for m in metas]
    out.append(
        f"> 说明：原始 Whisper 转写按语音停顿细分为 {len(segs)} 个小段，已合并为 "
        f"{len(paras)} 个自然段落；保留原始时间戳，文字未做任何改写/删减（未补标点）。"
    )
    out.append("---")
    out.append("")
    for ts, txt in paras:
        out.append(f"**[{ts}]** {txt}\n")

    dst = a.output or default_output(src)
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.chmod(dst, 0o644)
    print(f"[OK] {len(segs)} 段 → {len(paras)} 段")
    print(f"[OUT] {dst} ({os.path.getsize(dst)} bytes)")


if __name__ == "__main__":
    main()
