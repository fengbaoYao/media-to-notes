#!/usr/bin/env python3
"""歌曲（含背景音乐）转写：VAD 关闭 + 不依赖上文，避免整首歌被 VAD 吃掉。"""
import json
import os
import sys
import time

os.umask(0o022)

audio = sys.argv[1]
outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(audio)
hint = sys.argv[3] if len(sys.argv) > 3 else ""

os.environ["HF_HOME"] = "/root/.hermes/whisper-models/models"

from faster_whisper import WhisperModel

print("[song] loading large-v3 ...", flush=True)
t = time.time()
model = WhisperModel(
    "large-v3", device="cpu", compute_type="int8",
    local_files_only=True,
    download_root="/root/.hermes/whisper-models/models",
    cpu_threads=4,
)
print(f"[song] loaded in {time.time()-t:.1f}s", flush=True)

t = time.time()
segments, info = model.transcribe(
    audio,
    language="zh",
    beam_size=5,
    best_of=5,
    condition_on_previous_text=False,
    vad_filter=False,
    initial_prompt=hint or None,
    temperature=[0.0, 0.2, 0.4],
)
res = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]
print(f"[song] done {len(res)} segs in {time.time()-t:.1f}s", flush=True)

base = os.path.splitext(os.path.basename(audio))[0]
jp = os.path.join(outdir, f"{base}_转写.json")
mp = os.path.join(outdir, f"{base}_歌词转写.md")
with open(jp, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
with open(mp, "w", encoding="utf-8") as f:
    f.write(f"# {base}\n\n> 模型: large-v3 | 语言: zh | 时长: 02:19 | VAD off\n\n---\n\n")
    for r in res:
        m, s = int(r["start"] // 60), int(r["start"] % 60)
        f.write(f"**[{m:02d}:{s:02d}]** {r['text']}\n\n")
for p in (jp, mp):
    os.chmod(p, 0o644)
print("OK", jp, mp, flush=True)
