#!/usr/bin/env python3
"""Download + transcribe a Douyin video using the full URL."""
import asyncio, sys, os, json, time
sys.path.insert(0, '/root/.hermes/workflows')
sys.path.insert(0, '/root/.hermes')
from video_download.platforms.douyin import DouYinDownloader
from video_download.models import ResourceType
from video_download.downloader import fetch_sizes, download_file
from video_download.utils import deduplicate_resources, sanitize_filename
from pathlib import Path

FULL_URL = 'https://www.douyin.com/video/7637787533333646643'
DOWNLOAD_DIR = Path('/root/.hermes/downloads')
OUTPUT_BASE = Path('/home/your-user/笔记/视频转写工作区')

async def main():
    print('[1] Getting video info...', flush=True)
    async with DouYinDownloader(state_file='/root/.hermes/video_download/douyin_state.json') as dl:
        info = await dl.get_video_info(FULL_URL)
        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)
        target = videos[0]

        download_dir = DOWNLOAD_DIR
        download_dir.mkdir(parents=True, exist_ok=True)
        filename = sanitize_filename(f'{info.date_str}_{info.author}_4daoxiaoxingmenkan_1080p.mp4')
        filepath = download_dir / filename
        print(f'[2] Downloading: {target.label} ({target.width}x{target.height}) - {target.size_mb:.1f} MB', flush=True)
        t0 = time.time()
        ok = await download_file(target.urls[0], str(filepath))
        dl_elapsed = time.time() - t0
        if not ok:
            print('[ERR] Download failed', flush=True)
            return
        size = filepath.stat().st_size
        print(f'[3] Downloaded: {size/1024/1024:.1f} MB ({dl_elapsed:.0f}s)', flush=True)

    print('[4] Loading Whisper medium model...', flush=True)
    os.environ['HF_HOME'] = '/root/.hermes/whisper-models/models'
    from faster_whisper import WhisperModel
    t1 = time.time()
    model = WhisperModel('large-v3', device='cpu', compute_type='int8', local_files_only=True, download_root='/root/.hermes/whisper-models/models')
    print(f'[5] Model loaded in {time.time()-t1:.1f}s', flush=True)

    video_name = Path(filepath).stem
    output_dir = OUTPUT_BASE / video_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f'[6] Output dir: {output_dir}', flush=True)

    print('[7] Transcribing (zh, beam=5, VAD)...', flush=True)
    t2 = time.time()
    segments, seg_info = model.transcribe(str(filepath), language='zh', beam_size=5, vad_filter=True)
    results = []
    for seg in segments:
        results.append({'start': round(seg.start, 2), 'end': round(seg.end, 2), 'text': seg.text.strip()})
    print(f'[8] Transcribed {len(results)} segments in {time.time()-t2:.1f}s (lang={seg_info.language})', flush=True)

    # Save JSON
    with open(output_dir / f'{video_name}_转写.json', 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print('[9] JSON saved', flush=True)

    # Save transcript
    with open(output_dir / f'{video_name}_台词.md', 'w', encoding='utf-8') as f:
        f.write(f'# {video_name}\n\n> 模型: medium | 时长: {info.duration_str}\n\n---\n\n')
        for r in results:
            m, s = int(r['start']//60), int(r['start']%60)
            f.write(f'**[{m:02d}:{s:02d}]** {r["text"]}\n\n')
    print('[10] Transcript saved', flush=True)

    # Save AI prompt
    transcript_text = '\n'.join([f'[{int(r["start"]//60):02d}:{int(r["start"]%60):02d}] {r["text"]}' for r in results])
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
    print('[11] AI prompt saved', flush=True)

    total = time.time() - t1
    print(f'\n✅ ALL DONE in {total:.1f}s', flush=True)

if __name__ == '__main__':
    asyncio.run(main())
