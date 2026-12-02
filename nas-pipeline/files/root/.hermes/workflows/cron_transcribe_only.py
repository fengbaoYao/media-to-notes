#!/usr/bin/env python3
"""Step 2: Transcribe the already-downloaded Douyin video."""
import os, sys, json, time, shutil, subprocess
from pathlib import Path

os.environ['HF_HOME'] = '/root/.hermes/whisper-models/models'
os.umask(0o022)

DOWNLOAD_DIR = Path('/root/.hermes/downloads')
OUTPUT_BASE = Path('/home/your-user/笔记/视频转写工作区')
WHISPER_MODEL = 'medium'
WHISPER_LANG = 'zh'
VAULT_DIR = Path('/home/your-user/笔记/Ai和我的学习笔记')

# Find the downloaded video
videos = list(DOWNLOAD_DIR.glob("*绿宝*沉默*"))
if not videos:
    videos = list(DOWNLOAD_DIR.glob("*"))
    vids = [v for v in videos if v.stat().st_mtime > time.time() - 600]
    if vids:
        videos = vids

video_path = videos[0] if videos else None
print(f"Video: {video_path}", flush=True)
filepath = video_path

# Determine video name
video_name = filepath.stem
# Truncate to avoid filesystem issues
if len(video_name) > 200:
    # Keep the important parts: date, author, first chars of title
    parts = video_name.split('_')
    if len(parts) >= 3:
        video_name = f"{parts[0]}_{parts[1]}_{parts[2][:30]}"
    else:
        video_name = video_name[:200]

print(f"Video name: {video_name}", flush=True)
print(f"File size: {filepath.stat().st_size / 1024 / 1024:.1f} MB", flush=True)

# Check if ffprobe can read it
result = subprocess.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(filepath)], 
                       capture_output=True, text=True, timeout=10)
duration_str = f"{float(result.stdout.strip()):.0f}s" if result.stdout.strip() else "?"
print(f"Duration: {duration_str}", flush=True)

# Output dir
output_dir = OUTPUT_BASE / video_name
output_dir.mkdir(parents=True, exist_ok=True)
print(f"Output: {output_dir}", flush=True)

# Transcribe
print(f"Loading {WHISPER_MODEL}...", flush=True)
from faster_whisper import WhisperModel
t1 = time.time()
model = WhisperModel(WHISPER_MODEL, device='cpu', compute_type='int8_float32',
                     local_files_only=True,
                     download_root='/root/.hermes/whisper-models/models')
print(f"Model loaded in {time.time()-t1:.1f}s", flush=True)

t2 = time.time()
segments, seg_info = model.transcribe(str(filepath), language=WHISPER_LANG,
                                       beam_size=5, vad_filter=True)
results = []
for seg in segments:
    results.append({
        'start': round(seg.start, 2),
        'end': round(seg.end, 2),
        'text': seg.text.strip()
    })
elapsed = time.time() - t2
print(f"Transcribed: {len(results)} segments in {elapsed:.1f}s (lang={seg_info.language})", flush=True)

# Save results
j = output_dir / f'{video_name}_转写.json'
with open(j, 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
os.chmod(str(j), 0o644)
print(f"JSON: {j}", flush=True)

transcript_md = output_dir / f'{video_name}_台词.md'
with open(transcript_md, 'w', encoding='utf-8') as f:
    f.write(f'# {video_name}\n\n> 模型: {WHISPER_MODEL} | 时长: {duration_str}\n\n---\n\n')
    for r in results:
        m, s = int(r['start']//60), int(r['start']%60)
        f.write(f'**[{m:02d}:{s:02d}]** {r["text"]}\n\n')
os.chmod(str(transcript_md), 0o644)
print(f"Transcript: {transcript_md}", flush=True)

transcript_text = '\n'.join(
    [f'[{int(r["start"]//60):02d}:{int(r["start"]%60):02d}] {r["text"]}' for r in results]
)
prompt = f'''你是一个视频笔记整理助手。请根据以下视频转写内容整理笔记：

【要求】
1. 按语义分段整理，去除时间戳，合并碎句
2. 保留视频中的所有观点和细节，不要遗漏，不要归纳总结
3. 如果视频有清晰的结构，按结构分章节

【视频信息】
标题：{video_name}

【转写内容】
{transcript_text}'''
with open(output_dir / f'{video_name}_AI提示词.md', 'w', encoding='utf-8') as f:
    f.write(prompt)
os.chmod(str(output_dir / f'{video_name}_AI提示词.md'), 0o644)
print(f"AI prompt: {output_dir / video_name}_AI提示词.md", flush=True)

# Copy video
dest_video = output_dir / f'{video_name}_视频.mp4'
if not dest_video.exists():
    shutil.copy2(str(filepath), str(dest_video))
    os.chmod(str(dest_video), 0o644)
    print(f"Video copied", flush=True)

print(f"\nALL DONE!", flush=True)
print(f"Output directory: {output_dir}", flush=True)
