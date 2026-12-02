#!/usr/bin/env python3
"""
下载抖音视频（指定画质索引或自动选最高画质）。
用法: python3 download_douyin.py <抖音链接> [画质索引] [输出目录]
画质索引从 get_quality_options.py 获取。不指定画质则自动选最高。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from video_download.platforms.douyin import DouYinDownloader
from video_download.downloader import download_file
from video_download.models import ResourceType
from video_download.utils import deduplicate_resources, format_size


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 download_douyin.py <抖音链接> [画质索引] [输出目录]")
        sys.exit(1)

    share_url = sys.argv[1]
    quality_idx = int(sys.argv[2]) - 1 if len(sys.argv) >= 3 and sys.argv[2].isdigit() else None
    output_dir = sys.argv[3] if len(sys.argv) >= 4 else str(Path.home() / "Downloads")

    async with DouYinDownloader() as dl:
        info = await dl.get_video_info(share_url)
        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)

    if not videos:
        print("❌ 未找到可下载的视频资源")
        sys.exit(1)

    if quality_idx is None or quality_idx < 0:
        selected = videos[0]
        print(f"🎯 自动选择最高画质: {selected.label} ({selected.width}x{selected.height})")
    else:
        if quality_idx >= len(videos):
            print(f"❌ 无效的画质索引 {quality_idx + 1}，有效范围 1-{len(videos)}")
            sys.exit(1)
        selected = videos[quality_idx]
        print(f"✅ 已选择: {selected.label} ({selected.width}x{selected.height})")

    filename = f"douyin_{info.aweme_id}_{selected.height}p.mp4"
    filepath = Path(output_dir) / filename

    print(f"📥 开始下载...", flush=True)
    ok = await download_file(selected.urls[0], str(filepath))

    if ok:
        size = filepath.stat().st_size
        print(f"✅ 下载完成: {format_size(size)}")
        print(f"PATH:{filepath}")
    else:
        print("❌ 下载失败")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())