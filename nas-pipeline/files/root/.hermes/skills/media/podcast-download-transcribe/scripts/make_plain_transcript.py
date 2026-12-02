#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""transcribe_nas.py 的 JSON → 「原文全文.md」(纯原文，不做 AI 总结)。

做三件事（都是实测踩坑后固化的规则）：
  1. 按 ~90s 时间窗口分块（**绝不按句末标点分句** —— Whisper 中文转写无标点，
     全篇 `。` 计数常为 0，按句切会得到一整段万字墙）。
  2. 块内合并相邻 segment，跨 segment 边界按规则补空格，防英文词粘连
     ("Hugging"|"Face" → "Hugging Face")。
  3. 每块段首加 **[MM:SS]**，并顺带打印 ASCII 可疑 token 统计（定位 ASR 专有名词误识）。

用法：
  python3 make_plain_transcript.py <transcript.json> <out.md> --title "短标题" \
      [--window 90] [--meta "来源：小宇宙单集《...》"] [--meta "嘉宾：..."]

  --meta 可重复，逐行写进 md 头部（推荐写 来源/链接/嘉宾/音频时长/转写模型/说明）。
  不带 --meta 时头部只写标题 + 自动统计行。

输出：out.md（UTF-8）。stdout 打印 blocks/chars/时长 + ASCII token Top 25，便于
交付前人工核对专有名词（见 SKILL.md「交付前自检」）。
"""
import argparse
import collections
import json
import re
import sys

ASCII_TAIL_HEAD = set(".,!?;:)'\"%]}>")
WINDOW_DEFAULT = 90.0


def is_ascii_alnum(ch: str) -> bool:
    return ch.isascii() and ch.isalnum()


def need_space(prev_tail: str, next_head: str) -> bool:
    """前段尾 或 后段首 为 ASCII 字母/数字 或 ASCII 标点 → 插空格。"""
    if not prev_tail or not next_head:
        return False
    if is_ascii_alnum(prev_tail) or is_ascii_alnum(next_head):
        return True
    return prev_tail in ASCII_TAIL_HEAD or next_head in ASCII_TAIL_HEAD


def mmss(sec: float) -> str:
    s = int(sec)
    return f"{s // 60:02d}:{s % 60:02d}"


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("json_path")
    p.add_argument("out_path")
    p.add_argument("--title", default=None, help="短标题，默认取 json 文件名去后缀")
    p.add_argument("--window", type=float, default=WINDOW_DEFAULT, help="分段窗口秒数，默认 90")
    p.add_argument("--meta", action="append", default=[], help="头部元信息行，可重复")
    p.add_argument("--model-note", default=None, help="转写模型/参数说明行")
    return p.parse_args()


def main():
    args = parse_args()
    segs = json.load(open(args.json_path, encoding="utf-8"))
    if isinstance(segs, dict):  # 容错：偶尔包一层
        for v in segs.values():
            if isinstance(v, list):
                segs = v
                break
    segs = [s for s in segs if (s.get("text") or "").strip()]
    if not segs:
        sys.exit("[make_plain] no segments with text")

    stem = args.title or args.json_path.rsplit("/", 1)[-1].rsplit(".", 1)[0]

    blocks, cur_start, cur_tail, cur_parts = [], None, "", []
    for s in segs:
        t = s["text"].strip()
        if cur_start is None:
            cur_start, cur_tail, cur_parts = s["start"], t[-1], [t]
            continue
        if s["start"] - cur_start >= args.window:
            blocks.append((cur_start, "".join(cur_parts)))
            cur_start, cur_tail, cur_parts = s["start"], t[-1], [t]
            continue
        cur_parts.append((" " if need_space(cur_tail, t[0]) else "") + t)
        cur_tail = t[-1]
    if cur_parts:
        blocks.append((cur_start, "".join(cur_parts)))

    total_chars = sum(len(b[1]) for b in blocks)
    last_end = segs[-1]["end"]

    L = [f"# {stem} · 原文全文", ""]
    L += [f"- {m}" for m in args.meta]
    if args.model_note:
        L.append(f"- {args.model_note}")
    L.append(
        f"- **分段**：按 ~{int(args.window)} 秒时间窗口切分，段首为 `[MM:SS]`；"
        "**纯原文未经校对，专有名词可能有音近误识**，不做总结"
    )
    L.append(f"- **规模**：{len(segs)} 个音频片段 → {len(blocks)} 段，约 {total_chars} 字（{mmss(last_end)}）")
    L += ["", "---", ""]
    for st, txt in blocks:
        L += [f"**[{mmss(st)}]** {txt}", ""]

    open(args.out_path, "w", encoding="utf-8").write("\n".join(L).rstrip() + "\n")

    text = "\n".join(b[1] for b in blocks)
    zhong = sum(text.count(c) for c in "。！？；")
    tok = collections.Counter(re.findall(r"[A-Za-z][A-Za-z0-9\-\+\.]{1,}", text))
    print(f"[make_plain] OK -> {args.out_path}")
    print(f"[make_plain] blocks={len(blocks)} chars={total_chars} dur={mmss(last_end)} "
          f"zh_punct={zhong} (≈0 = 正常，见 SKILL.md 坑)")
    print(f"[make_plain] ASCII tokens (Top 25，逐个人工核对拼写): {tok.most_common(25)}")
    print("[make_plain] 提示：再对关键中文词做计数比对（如 '青云' vs '群文'），"
          "数量悬殊的那个多半是 ASR 误识，列成表交给用户，勿静默改原文。")


if __name__ == "__main__":
    main()
