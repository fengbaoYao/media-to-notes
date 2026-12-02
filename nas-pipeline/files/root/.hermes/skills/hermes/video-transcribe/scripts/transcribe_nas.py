#!/usr/bin/env python3
"""
Standalone NAS video transcription script.
Called by video_pipeline.py to transcribe downloaded videos.

Usage:
    transcribe_nas.py <video_path> [output_dir]

Environment:
    HF_HOME          — whisper model cache dir (default: /root/.hermes/whisper-models/models)
    WHISPER_MODEL    — model size: large-v3, medium (default), small, base, tiny
    WHISPER_LANGUAGE — language code (default: zh). Omit or empty for auto-detect.

Output (saved to output_dir or alongside video_path):
    {video_name}_转写.json   — full transcription segments
    {video_name}_台词.md     — timestamped transcript markdown
    {video_name}_AI提示词.md — prompt for AI note generation
"""

import os
import sys
import json
import time
from pathlib import Path


def main():
    os.umask(0o022)  # prevent 0000 perms in background processes

    if len(sys.argv) < 2:
        print("Usage: transcribe_nas.py <video_path> [output_dir]", file=sys.stderr)
        sys.exit(1)

    video_path = Path(sys.argv[1])
    if not video_path.exists():
        print(f"❌ Video not found: {video_path}", file=sys.stderr)
        sys.exit(1)

    # Output directory: arg[2] or alongside video
    if len(sys.argv) >= 3:
        output_dir = Path(sys.argv[2])
    else:
        output_dir = video_path.parent

    output_dir.mkdir(parents=True, exist_ok=True)

    video_name_base = video_path.stem
    print(f"[transcribe] Video: {video_path.name}", flush=True)
    print(f"[transcribe] Output: {output_dir}/", flush=True)

    # Model config from env
    hf_home = os.environ.get("HF_HOME", "/root/.hermes/whisper-models/models")
    model_size = os.environ.get("WHISPER_MODEL", "medium")
    language = os.environ.get("WHISPER_LANGUAGE", "zh")
    if language == "" or language == "auto":
        language = None  # auto-detect
    # 2026-10-12 提速参数（默认值与历史行为一致）
    #   WHISPER_BEAM=1 + WHISPER_BEST_OF=1 + WHISPER_COND_PREV=0 → 实测 1.79x 实时（beam5 仅 0.92x）
    #   批量长视频场景建议开启；单条高质量场景保持默认 beam=5
    beam_size = int(os.environ.get("WHISPER_BEAM", "5"))
    best_of = int(os.environ.get("WHISPER_BEST_OF", "1" if beam_size == 1 else "5"))
    cond_prev = os.environ.get("WHISPER_COND_PREV", "1") not in ("0", "false", "False", "no")
    threads = int(os.environ.get("OMP_NUM_THREADS", "0")) or 0

    os.environ["HF_HOME"] = hf_home

    from faster_whisper import WhisperModel

    print(f"[transcribe] Loading {model_size}...", flush=True)
    t1 = time.time()
    model = WhisperModel(
        model_size,
        device="cpu",
        compute_type="int8",
        local_files_only=True,
        download_root=str(hf_home),
        cpu_threads=threads,
    )
    print(f"[transcribe] Model loaded in {time.time()-t1:.1f}s", flush=True)

    lang_label = language if language else "auto"
    print(f"[transcribe] Starting (lang={lang_label}, beam={beam_size}, best_of={best_of}, "
          f"cond_prev={cond_prev}, threads={threads or 'auto'}, VAD)...", flush=True)
    t2 = time.time()
    segments, seg_info = model.transcribe(
        str(video_path),
        language=language,
        beam_size=beam_size,
        best_of=best_of,
        condition_on_previous_text=cond_prev,
        vad_filter=True,
    )

    results = []
    for seg in segments:
        results.append({
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": seg.text.strip(),
        })

    elapsed = time.time() - t2
    detected_lang = seg_info.language
    print(f"[transcribe] Done: {len(results)} segments in {elapsed:.1f}s (lang={detected_lang})", flush=True)

    # === Save files ===
    json_path = output_dir / f"{video_name_base}_转写.json"
    transcript_path = output_dir / f"{video_name_base}_台词.md"
    prompt_path = output_dir / f"{video_name_base}_AI提示词.md"

    # JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    os.chmod(json_path, 0o644)
    print(f"[save] JSON → {json_path.name}", flush=True)

    # Transcript markdown
    with open(transcript_path, "w", encoding="utf-8") as f:
        f.write(f"# {video_name_base}\n\n> 模型: {model_size} | 语言: {detected_lang} | 时长: ~\n\n---\n\n")
        for r in results:
            m, s = int(r["start"] // 60), int(r["start"] % 60)
            f.write(f"**[{m:02d}:{s:02d}]** {r['text']}\n\n")
    os.chmod(transcript_path, 0o644)
    print(f"[save] Transcript → {transcript_path.name}", flush=True)

    # AI prompt
    transcript_text = "\n".join(
        f"[{int(r['start'] // 60):02d}:{int(r['start'] % 60):02d}] {r['text']}"
        for r in results
    )
    prompt = f"""你是一个视频笔记整理助手。请根据以下视频转写内容整理笔记：

【要求】
1. 按语义分段整理，去除时间戳，合并碎句
2. 保留视频中的所有观点和细节，不要遗漏，不要归纳总结
3. 如果视频有清晰的结构，按结构分章节

【视频信息】
标题：{video_name_base}

【转写内容】
{transcript_text}"""
    with open(prompt_path, "w", encoding="utf-8") as f:
        f.write(prompt)
    os.chmod(prompt_path, 0o644)
    print(f"[save] AI prompt → {prompt_path.name}", flush=True)

    print(f"\n✅ Transcription complete: {output_dir}", flush=True)


if __name__ == "__main__":
    main()
