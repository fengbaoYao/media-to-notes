#!/usr/bin/env python3
"""
获取抖音视频所有画质选项，打印供用户选择（不下载）。
用法: python3 get_quality_options.py <抖音链接>
"""
import asyncio
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from video_download.platforms.douyin import DouYinDownloader
from video_download.models import ResourceType
from video_download.utils import deduplicate_resources


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 get_quality_options.py <抖音链接>")
        sys.exit(1)

    share_url = sys.argv[1]

    print("📡 正在获取视频信息...", flush=True)

    try:
        async with DouYinDownloader() as dl:
            info = await dl.get_video_info(share_url)
    except Exception as e:
        print(f"❌ 获取视频信息失败: {e}")
        sys.exit(1)

    videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
    videos = deduplicate_resources(videos)
    videos.sort(key=lambda r: r.height, reverse=True)

    if not videos:
        print("❌ 未找到可下载的视频资源")
        sys.exit(1)

    result = {
        "title": info.title,
        "author": info.author,
        "duration": info.duration_str,
        "options": [
            {
                "index": i + 1,
                "label": r.label.replace("视频-", ""),
                "width": r.width,
                "height": r.height,
                "quality": f"{r.height}p",
            }
            for i, r in enumerate(videos)
        ]
    }

    print("JSON_START")
    print(json.dumps(result, ensure_ascii=False))
    print("JSON_END")

if __name__ == "__main__":
    asyncio.run(main())