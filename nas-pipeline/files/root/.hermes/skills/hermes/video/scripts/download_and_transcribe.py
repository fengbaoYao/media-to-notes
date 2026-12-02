#!/usr/bin/env python3
"""
Download + transcribe a Douyin video.

Usage (CLI args — preferred):
    python3 download_and_transcribe.py \\
        --url https://www.douyin.com/video/XXXX \\
        --quality 0 \\
        --model large-v3 \\
        --lang zh

Usage (edit-and-run — fallback):
    Edit FULL_URL / QUALITY_INDEX / WHISPER_MODEL at the top of main(),
    then:  python3 download_and_transcribe.py

Why this script exists:
    video_pipeline.py uses Douyin's full title (which often includes long
    descriptions) as filename, causing [Errno 36] File name too long on
    many videos. This script truncates to 50 chars via sanitize_filename.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, '/root/.hermes/workflows')
sys.path.insert(0, '/root/.hermes')
from video_download.platforms.douyin import DouYinDownloader
from video_download.models import ResourceType
from video_download.downloader import fetch_sizes, download_file
from video_download.utils import deduplicate_resources, sanitize_filename

# ── Defaults (overridden by CLI args when provided) ──────────────────
DEFAULT_URL = 'https://www.douyin.com/video/PLACEHOLDER'
DEFAULT_QUALITY = 0          # 0 = highest, 1 = next, etc.
DOWNLOAD_DIR = Path('/root/.hermes/downloads')
OUTPUT_BASE = Path('/home/your-user/笔记/视频转写工作区')
DEFAULT_MODEL = 'medium'
DEFAULT_LANG = 'zh'
# ──────────────────────────────────────────────────────────────────────


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Download + transcribe a Douyin video')
    p.add_argument('--url', default=DEFAULT_URL,
                   help='Douyin video URL (default: placeholder)')
    p.add_argument('--quality', type=int, default=DEFAULT_QUALITY,
                   help='Quality index (0=highest, default: %(default)s)')
    p.add_argument('--model', default=DEFAULT_MODEL,
                   choices=['large-v3', 'medium', 'small', 'base', 'tiny'],
                   help='Whisper model (default: %(default)s)')
    p.add_argument('--lang', default=DEFAULT_LANG,
                   help='Whisper language (default: %(default)s)')
    return p.parse_args()


async def get_video_info(url: str, quality_index: int):
    """Download video, return (info, target_resource, filepath)."""
    state_file = '/root/.hermes/video_download/douyin_state.json'
    async with DouYinDownloader(state_file=state_file) as dl:
        info = await dl.get_video_info(url)
        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)
        target = videos[quality_index]

        download_dir = DOWNLOAD_DIR
        download_dir.mkdir(parents=True, exist_ok=True)
        # Truncate title to 50 chars to avoid filename-too-long errors
        short_title = info.title[:50]
        filename = sanitize_filename(
            f'{info.date_str}_{info.author}_{short_title}_{target.label}.mp4'
        )
        filepath = download_dir / filename

        print(f'[download] {target.label} ({target.width}x{target.height})'
              f' - {target.size_mb:.1f} MB', flush=True)
        t0 = time.time()
        ok = await download_file(target.urls[0], str(filepath))
        elapsed = time.time() - t0
        if not ok:
            raise RuntimeError('Download failed')
        size = filepath.stat().st_size
        print(f'[download] Done: {size/1024/1024:.1f} MB ({elapsed:.0f}s)',
              flush=True)

        return info, target, filepath


def transcribe_video(filepath: Path, model_name: str, lang: str) -> list:
    """Transcribe video with Whisper. Returns list of segment dicts."""
    os.environ['HF_HOME'] = '/root/.hermes/whisper-models/models'
    from faster_whisper import WhisperModel

    print(f'[transcribe] Loading {model_name}...', flush=True)
    t1 = time.time()
    model = WhisperModel(model_name, device='cpu', compute_type='int8',
                         local_files_only=True,
                         download_root='/root/.hermes/whisper-models/models')
    print(f'[transcribe] Model loaded in {time.time()-t1:.1f}s', flush=True)

    print(f'[transcribe] Starting (lang={lang}, beam=5, VAD)...', flush=True)
    t2 = time.time()
    segments, seg_info = model.transcribe(
        str(filepath), language=lang, beam_size=5, vad_filter=True
    )
    results = []
    for seg in segments:
        results.append({
            'start': round(seg.start, 2),
            'end': round(seg.end, 2),
            'text': seg.text.strip()
        })
    print(f'[transcribe] Done: {len(results)} segments in '
          f'{time.time()-t2:.1f}s (lang={seg_info.language})', flush=True)
    return results


def save_results(results: list, video_name: str, output_dir: Path,
                 duration_str: str, model_name: str):
    """Save JSON, transcript markdown, and AI prompt."""
    os.umask(0o022)  # prevent 0000 permissions

    # JSON
    j = output_dir / f'{video_name}_转写.json'
    with open(j, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print('[save] JSON saved', flush=True)

    # Transcript markdown
    transcript = output_dir / f'{video_name}_台词.md'
    with open(transcript, 'w', encoding='utf-8') as f:
        f.write(f'# {video_name}\n\n> 模型: {model_name} | 时长: {duration_str}'
                f'\n\n---\n\n')
        for r in results:
            m, s = int(r['start'] // 60), int(r['start'] % 60)
            f.write(f'**[{m:02d}:{s:02d}]** {r["text"]}\n\n')
    print('[save] Transcript saved', flush=True)

    # AI prompt
    transcript_text = '\n'.join(
        [f'[{int(r["start"]//60):02d}:{int(r["start"]%60):02d}] {r["text"]}'
         for r in results]
    )
    prompt = (
        '你是一个视频笔记整理助手。请根据以下视频转写内容整理笔记：\n\n'
        '【要求】\n'
        '1. 按语义分段整理，去除时间戳，合并碎句\n'
        '2. 保留视频中的所有观点和细节，不要遗漏，不要归纳总结\n'
        '3. 如果视频有清晰的结构，按结构分章节\n\n'
        f'【视频信息】\n标题：{video_name}\n\n'
        f'【转写内容】\n{transcript_text}'
    )
    with open(output_dir / f'{video_name}_AI提示词.md', 'w',
              encoding='utf-8') as f:
        f.write(prompt)
    print('[save] AI prompt saved', flush=True)

    # Fix permissions on all output files
    for f_path in output_dir.glob('*'):
        os.chmod(f_path, 0o644)


async def main():
    args = parse_args()
    url = args.url
    quality_index = args.quality
    model_name = args.model
    lang = args.lang

    print(f'[1/5] Getting video info: {url}', flush=True)
    info, target, filepath = await get_video_info(url, quality_index)

    # Use a short output directory name (video ID + quality label)
    video_id = args.url.rstrip('/').split('/')[-1].split('?')[0][:12]
    short_label = target.label.replace(' ', '_')
    out_dir_name = f'{video_id}_{short_label}'
    output_dir = OUTPUT_BASE / out_dir_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f'[2/5] Output dir: {output_dir}', flush=True)

    # Use the filename stem for the output filenames (short enough)
    video_name = Path(filepath).stem

    print(f'[3/5] Transcribing...', flush=True)
    results = transcribe_video(filepath, model_name, lang)

    print(f'[4/5] Saving results...', flush=True)
    save_results(results, video_name, output_dir, info.duration_str, model_name)

    # Copy video into output dir
    import shutil
    dest_video = output_dir / filepath.name
    if not dest_video.exists():
        shutil.move(str(filepath), str(dest_video))
        os.chmod(dest_video, 0o644)
        print(f'[4/5] Video moved to {dest_video}', flush=True)

    print(f'[5/5] ALL DONE', flush=True)
    print(f'\n📁 {output_dir}')
    print(f'   Next: AI reads AI提示词.md → generates notes → copies to vault → syncs to Kodo')


if __name__ == '__main__':
    asyncio.run(main())
