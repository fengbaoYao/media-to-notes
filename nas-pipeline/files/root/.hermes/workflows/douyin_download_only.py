#!/usr/bin/env python3.11
"""仅下载抖音视频（不转写）。最高画质。

用法:
  python3.11 douyin_download_only.py --url <抖音URL> [--quality 0]
"""
import argparse
import asyncio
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

DOWNLOAD_DIR = Path(os.environ.get('DOWNLOAD_DIR', '/root/.hermes/downloads'))


def parse_args():
    p = argparse.ArgumentParser(description='Download a Douyin video only')
    p.add_argument('--url', required=True)
    p.add_argument('--quality', type=int, default=0,
                   help='Quality index (0=highest)')
    return p.parse_args()


async def main():
    os.umask(0o022)
    args = parse_args()
    state_file = '/root/.hermes/video_download/douyin_state.json'
    async with DouYinDownloader(state_file=state_file) as dl:
        print(f'[info] {args.url}', flush=True)
        info = await dl.get_video_info(args.url)
        print(f'[info] title={info.title}\n[info] author={info.author} '
              f'date={info.date_str} duration={info.duration_str}', flush=True)
        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)
        for i, v in enumerate(videos):
            print(f'  [{i}] {v.label} {v.width}x{v.height} {v.size_mb:.1f}MB',
                  flush=True)
        target = videos[args.quality]

        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        filename = sanitize_filename(
            f'{info.date_str}_{info.author}_{info.title[:50]}_{target.label}.mp4')
        filepath = DOWNLOAD_DIR / filename
        print(f'[download] {target.label} ({target.width}x{target.height}) '
              f'- {target.size_mb:.1f} MB', flush=True)
        t0 = time.time()
        ok = await download_file(target.urls[0], str(filepath))
        if not ok:
            raise RuntimeError('Download failed')
        os.chmod(filepath, 0o644)
        size = filepath.stat().st_size
        print(f'[download] DONE {size/1024/1024:.1f} MB '
              f'({time.time()-t0:.0f}s)', flush=True)
        print(f'PATH={filepath}', flush=True)


if __name__ == '__main__':
    asyncio.run(main())
