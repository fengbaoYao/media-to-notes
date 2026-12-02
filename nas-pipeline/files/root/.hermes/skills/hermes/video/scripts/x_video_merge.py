#!/usr/bin/env python3.11
"""Merge shard JSONs into the final _转写.json / _台词.md / _AI提示词.md."""
import json, os, subprocess, sys
from pathlib import Path

os.umask(0o022)
video = Path(sys.argv[1]); out_dir = Path(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 3
dur = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)]).decode())

segs = []
for i in range(n):
    p = out_dir / f"_shard{i}.json"
    if not p.exists():
        sys.exit(f"missing {p}")
    part = json.load(open(p, encoding="utf-8"))
    print(f"[shard {i}] {len(part)} segs, {part[0]['start']:.0f}s → {part[-1]['end']:.0f}s")
    segs.extend(part)

segs.sort(key=lambda s: s["start"])
dedup, gaps = [], []
for s in segs:
    if not s["text"].strip():
        continue
    if dedup and s["start"] < dedup[-1]["start"]:
        continue
    if dedup and s["start"] < dedup[-1]["end"] - 0.5 and s["text"][:15] == dedup[-1]["text"][:15]:
        continue
    if dedup and s["start"] - dedup[-1]["end"] > 30:
        gaps.append((dedup[-1]["end"], s["start"]))
    dedup.append(s)

def hhmmss(x):
    x = int(x); return f"{x//3600:02d}:{(x%3600)//60:02d}:{x%60:02d}"

base = video.stem
jp, mp, pp = (out_dir / f"{base}{sfx}" for sfx in ("_转写.json", "_台词.md", "_AI提示词.md"))
json.dump(dedup, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
with open(mp, "w", encoding="utf-8") as f:
    f.write(f"# {base}\n\n> 模型: faster-whisper large-v3 | 语言: en | 时长: {hhmmss(dur)} | 分段: {n}\n\n---\n\n")
    for r in dedup:
        f.write(f"**[{hhmmss(r['start'])}]** {r['text']}\n\n")
with open(pp, "w", encoding="utf-8") as f:
    f.write("\n".join(f"[{hhmmss(r['start'])}] {r['text']}" for r in dedup))
for p in (jp, mp, pp):
    os.chmod(p, 0o644)

words = sum(len(s["text"].split()) for s in dedup)
print(f"[merged] {len(dedup)} segs, {words} words, coverage {dedup[-1]['end']/dur*100:.1f}%")
if gaps:
    print("[gaps >30s]", ", ".join(f"{hhmmss(a)}-{hhmmss(b)}" for a, b in gaps[:10]))
print(f"[save] {jp}\n[save] {mp}\n[save] {pp}")
