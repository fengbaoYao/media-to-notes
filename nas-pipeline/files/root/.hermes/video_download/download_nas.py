#!/usr/bin/env python3
"""
NAS Docker 环境下下载抖音视频。
使用 headless Chromium + storage_state（无需外部 Chrome）。

用法:
  # 自动选最高画质
  python3 download_nas.py <抖音链接> [输出目录]

  # 指定画质（1080p / 4k / wf（无水印））
  python3 download_nas.py <抖音链接> --quality 1080p [输出目录]

  # 列出所有画质选项（不下载）
  python3 download_nas.py <抖音链接> --list

环境变量:
  DOUYIN_STATE_FILE  - storage_state JSON 路径（默认 ~/.hermes/video_download/douyin_state.json）
  DOWNLOAD_DIR       - 默认下载目录（默认 ~/Downloads）
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from video_download.platforms.douyin import DouYinDownloader
from video_download.downloader import fetch_sizes, download_file
from video_download.models import ResourceType, VideoQuality
from video_download.utils import deduplicate_resources, format_size, sanitize_filename


async def list_qualities(dl: DouYinDownloader, share_url: str):
    info = await dl.get_video_info(share_url)
    videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
    await fetch_sizes(videos)
    videos = deduplicate_resources(videos)
    videos.sort(key=lambda r: r.height, reverse=True)

    result = {
        "title": info.title,
        "author": info.author,
        "duration": info.duration_str,
        "aweme_id": info.aweme_id,
        "qualities": [
            {
                "index": i + 1,
                "label": r.label.replace("视频-", ""),
                "width": r.width,
                "height": r.height,
                "size": format_size(r.size_bytes),
                "field_path": r.field_path,
            }
            for i, r in enumerate(videos)
        ]
    }
    print("JSON_START")
    print(json.dumps(result, ensure_ascii=False))
    print("JSON_END")


async def download_video(dl: DouYinDownloader, share_url: str, quality: str, output_dir: str):
    info = await dl.get_video_info(share_url)
    videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
    await fetch_sizes(videos)
    videos = deduplicate_resources(videos)
    videos.sort(key=lambda r: r.height, reverse=True)

    if not videos:
        print("❌ 未找到可下载的视频资源")
        return False

    if quality == "4k":
        target = videos[0] if videos[0].height >= 2160 else videos[0]
    elif quality == "1080p":
        target = next((v for v in videos if v.height == 1080), videos[0])
    elif quality == "720p":
        target = next((v for v in videos if v.height == 720), videos[-1])
    elif quality == "wf":
        wf = info.get_resource_by_field("download_addr")
        target = wf if wf else videos[0]
    else:
        target = videos[0]

    filename = f"{info.date_str}_{info.author}_{info.title[:50]}_{target.label.replace('视频-', '')}.mp4"
    filename = sanitize_filename(filename)
    filepath = Path(output_dir) / filename

    print(f"📥 下载: {target.label} ({target.width}x{target.height}) → {filepath}")
    ok = await download_file(target.urls[0], str(filepath))

    if ok:
        size = filepath.stat().st_size
        print(f"✅ 下载完成: {format_size(size)}")
        print(f"FILE:{filepath}")
        return True
    else:
        print("❌ 下载失败")
        return False


async def main():
    parser = argparse.ArgumentParser(description="NAS Docker 抖音视频下载")
    parser.add_argument("url", help="抖音分享链接")
    parser.add_argument("output_dir", nargs="?", default=None, help="输出目录")
    parser.add_argument("--quality", "-q", default="best",
                        choices=["4k", "1080p", "720p", "wf", "best"],
                        help="画质选择 (4k/1080p/720p/wf/best)")
    parser.add_argument("--list", "-l", action="store_true", help="仅列出画质选项")
    parser.add_argument("--state-file", default=None, help="douyin_state.json 路径")
    args = parser.parse_args()

    output_dir = args.output_dir or os.environ.get("DOWNLOAD_DIR", "/opt/data/downloads")

    dl = DouYinDownloader(state_file=args.state_file)
    async with dl:
        if args.list:
            await list_qualities(dl, args.url)
        else:
            await download_video(dl, args.url, args.quality, output_dir)


import os

if __name__ == "__main__":
    asyncio.run(main())