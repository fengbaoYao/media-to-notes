#!/usr/bin/env python3
"""Download + transcribe a Douyin video with file logging."""
import asyncio, sys, os, json, time, shutil, logging
from pathlib import Path

sys.path.insert(0, '/root/.hermes/workflows')
sys.path.insert(0, '/root/.hermes')
from video_download.platforms.douyin import DouYinDownloader
from video_download.models import ResourceType
from video_download.downloader import fetch_sizes, download_file
from video_download.utils import deduplicate_resources, sanitize_filename

URL = 'https://www.douyin.com/video/7642506250864856346'
QUALITY_INDEX = 1  # 2K
DOWNLOAD_DIR = Path('/root/.hermes/downloads')
OUTPUT_BASE = Path('/home/your-user/笔记/视频转写工作区')
WHISPER_MODEL = 'medium'
WHISPER_LANG = 'zh'

LOG = Path('/root/.hermes/workflows/cron_job.log')
logging.basicConfig(filename=str(LOG), level=logging.INFO, format='%(asctime)s %(message)s', force=True)

def log(msg):
    print(msg, flush=True)
    logging.info(msg)

async def get_video_info(url):
    async with DouYinDownloader(state_file='/root/.hermes/video_download/douyin_state.json') as dl:
        info = await dl.get_video_info(url)
        log(f'Title: {info.title}')
        log(f'Author: {info.author}')
        log(f'Duration: {info.duration_str}')

        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)

        for i, v in enumerate(videos):
            log(f'Quality {i}: {v.label} ({v.width}x{v.height}) - {v.size_mb:.1f}MB')

        target = videos[QUALITY_INDEX]
        log(f'Selected: {target.label} ({target.width}x{target.height}) - {target.size_mb:.1f} MB')

        download_dir = DOWNLOAD_DIR
        download_dir.mkdir(parents=True, exist_ok=True)
        filename = sanitize_filename(f'{info.date_str}_{info.author}_{info.title[:50]}_{target.label}.mp4')
        filepath = download_dir / filename

        t0 = time.time()
        ok = await download_file(target.urls[0], str(filepath))
        elapsed = time.time() - t0
        if not ok:
            raise RuntimeError('Download failed')
        size = filepath.stat().st_size
        os.chmod(str(filepath), 0o644)
        log(f'Downloaded: {size/1024/1024:.1f} MB ({elapsed:.0f}s)')

        return info, target, filepath

def transcribe_video(filepath, duration_str):
    os.environ['HF_HOME'] = '/root/.hermes/whisper-models/models'
    from faster_whisper import WhisperModel

    log(f'Loading {WHISPER_MODEL}...')
    t1 = time.time()
    model = WhisperModel(WHISPER_MODEL, device='cpu', compute_type='int8_float32',
                         local_files_only=True,
                         download_root='/root/.hermes/whisper-models/models')
    log(f'Model loaded in {time.time()-t1:.1f}s')

    log(f'Transcribing (lang={WHISPER_LANG}, beam=5, VAD)...')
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
    log(f'Done: {len(results)} segments in {elapsed:.1f}s (lang={seg_info.language})')
    return results

def save_results(results, video_name, output_dir, duration_str, filepath):
    os.umask(0o022)

    j = output_dir / f'{video_name}_转写.json'
    with open(j, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    os.chmod(str(j), 0o644)
    log(f'JSON saved')

    transcript = output_dir / f'{video_name}_台词.md'
    with open(transcript, 'w', encoding='utf-8') as f:
        f.write(f'# {video_name}\n\n> 模型: {WHISPER_MODEL} | 时长: {duration_str}\n\n---\n\n')
        for r in results:
            m, s = int(r['start']//60), int(r['start']%60)
            f.write(f'**[{m:02d}:{s:02d}]** {r["text"]}\n\n')
    os.chmod(str(transcript), 0o644)
    log(f'Transcript saved')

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
    log(f'AI prompt saved')

    try:
        dest_video = output_dir / f'{video_name}_视频.mp4'
        if not dest_video.exists():
            shutil.copy2(str(filepath), str(dest_video))
            os.chmod(str(dest_video), 0o644)
            log(f'Video copied to output dir')
    except Exception as e:
        log(f'Warning: could not copy video: {e}')

async def main():
    log('=== START ===')
    log(f'[1/5] Getting video info: {URL}')
    info, target, filepath = await get_video_info(URL)

    video_name = Path(filepath).stem
    output_dir = OUTPUT_BASE / video_name
    output_dir.mkdir(parents=True, exist_ok=True)
    log(f'[2/5] Output dir: {output_dir}')

    log(f'[3/5] Transcribing...')
    results = transcribe_video(filepath, info.duration_str)

    log(f'[4/5] Saving results...')
    save_results(results, video_name, output_dir, info.duration_str, filepath)

    log(f'[5/5] ALL DONE')
    log(f'Output: {output_dir}')

if __name__ == '__main__':
    asyncio.run(main())
