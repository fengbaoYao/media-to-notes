#!/usr/bin/env python3.11
"""英文课程视频 → 带时间码逐字稿（faster-whisper）

输出（<out>/<视频名>/）：
  _转写.json  segments[{start,end,text}]
  _台词.md    **[mm:ss]** text（每段一行）

用法：
  python3.11 transcribe_en.py <video> <out_dir> [model]
环境变量：
  WHISPER_LANGUAGE  默认 en
  WHISPER_BEAM      默认 5
  OMP_NUM_THREADS   CPU 线程数（并行跑多个时设 2）
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/python3.11/dist-packages")

VIDEO = Path(sys.argv[1])
OUT = Path(sys.argv[2])
MODEL = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("WHISPER_MODEL", "distil-large-v3")
LANG = os.environ.get("WHISPER_LANGUAGE", "en")
BEAM = int(os.environ.get("WHISPER_BEAM", "5"))
THREADS = int(os.environ.get("OMP_NUM_THREADS", "0")) or 0
HF = os.environ.setdefault("HF_HOME", "/root/.hermes/whisper-models/models")

PROMPT = ("Stanford CS lecture on large language models. Terms: PPO, GRPO, RLHF, reward model, "
          "Bradley-Terry, tokenizer, logits, softmax, cross-entropy, bits per byte, perplexity, "
          "gradient, policy gradient, KL divergence, SFT, transformer, attention, embedding.")

OUT.mkdir(parents=True, exist_ok=True)
os.chmod(OUT, 0o755)
name = VIDEO.stem
js = OUT / "_转写.json"
md = OUT / "_台词.md"
if js.exists() and json.loads(js.read_text()).get("segments"):
    print(f"[skip] {name} 已有转写", flush=True)
    sys.exit(0)

from faster_whisper import WhisperModel

t0 = time.time()
print(f"[{name}] 加载 {MODEL} ...", flush=True)
model = WhisperModel(MODEL, device="cpu", compute_type="int8", cpu_threads=THREADS,
                     local_files_only=True, download_root=HF)
print(f"[{name}] 模型就绪 {time.time()-t0:.1f}s，开始转写", flush=True)

segments, info = model.transcribe(
    str(VIDEO), language=LANG, beam_size=BEAM, vad_filter=True,
    vad_parameters={"min_silence_duration_ms": 500},
    condition_on_previous_text=False, initial_prompt=PROMPT,
    word_timestamps=False,
)

rows, last_log = [], time.time()
for seg in segments:
    txt = seg.text.strip()
    if not txt:
        continue
    rows.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": txt})
    now = time.time()
    if now - last_log > 60:
        sp = rows[-1]["start"] / max(now - t0, 1)          # 音频秒 / 墙钟秒
        eta = (info.duration - rows[-1]["start"]) / sp if sp > 0 else 0
        print(f"[{name}] {rows[-1]['start']/60:.1f}/{info.duration/60:.1f} min  "
              f"{sp:.2f}x 实时  剩 ~{eta/60:.0f} min", flush=True)
        last_log = now

el = time.time() - t0
js.write_text(json.dumps({"video": str(VIDEO), "model": MODEL, "language": info.language,
                          "duration": info.duration, "elapsed": round(el, 1),
                          "segments": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


def ts(s):
    s = int(s)
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


lines = [f"# {name}", "",
         f"> 模型: {MODEL} | 语言: {info.language} | 时长: {info.duration:.0f}s | 段落: {len(rows)}", "", "---", ""]
for r in rows:
    lines.append(f"**[{ts(r['start'])}]** {r['text']}")
    lines.append("")
md.write_text("\n".join(lines), encoding="utf-8")
os.chmod(js, 0o644)
os.chmod(md, 0o644)
sp = info.duration / el
print(f"[done] {name}: {len(rows)} 段，用时 {el/60:.1f} min（{sp:.2f}x 实时）→ {md}", flush=True)
