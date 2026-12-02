#!/usr/bin/env python3.11
"""Transcribe one time-slice of a video. Usage:
   x_shard_one.py <video> <out_json> <idx> <start_sec> <end_sec> [threads]
Timestamps returned by faster-whisper clip_timestamps are ABSOLUTE."""
import json, os, sys, time

os.umask(0o022)
os.environ["HF_HOME"] = "/root/.hermes/whisper-models/models"
MODEL = os.environ.get("X_MODEL", "large-v3")
LANG = os.environ.get("X_LANG", "en")
BEAM = int(os.environ.get("WHISPER_BEAM", "1"))
OVERLAP = 5.0

video, out_json, idx, start, end = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
threads = int(sys.argv[6]) if len(sys.argv) > 6 else 2

from faster_whisper import WhisperModel
t0 = time.time()
m = WhisperModel(MODEL, device="cpu", compute_type="int8", local_files_only=True,
                 download_root="/root/.hermes/whisper-models/models", cpu_threads=threads)
segs, info = m.transcribe(video, language=LANG, beam_size=BEAM, best_of=1,
                          condition_on_previous_text=False,
                          clip_timestamps=f"{start},{end}")
out = []
for s in segs:
    t = s.start  # absolute
    if idx > 0 and t < start + OVERLAP - 1e-6:
        continue
    out.append({"start": round(t, 2), "end": round(s.end, 2), "text": s.text.strip()})
json.dump(out, open(out_json, "w", encoding="utf-8"), ensure_ascii=False)
print(f"[shard {idx}] {start:.0f}-{end:.0f}s → {len(out)} segs in {(time.time()-t0)/60:.1f}min", flush=True)
