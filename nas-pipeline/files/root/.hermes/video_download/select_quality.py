#!/usr/bin/env python3
"""
获取抖音视频所有画质选项，展示给用户选择，然后下载。
用法: python3 select_quality.py <抖音链接> [输出目录]
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from video_download.platforms.douyin import DouYinDownloader
from video_download.downloader import fetch_sizes, download_file
from video_download.models import ResourceType
from video_download.utils import deduplicate_resources, format_size, sanitize_filename


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 select_quality.py <抖音链接> [输出目录]")
        sys.exit(1)

    share_url = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) >= 3 else str(Path.home() / "Downloads")

    print(f"📡 正在获取视频信息: {share_url[:60]}...")

    try:
        async with DouYinDownloader() as dl:
            info = await dl.get_video_info(share_url)
            video_resources = [r for r in info.resources if r.type == ResourceType.VIDEO]
            await fetch_sizes(video_resources)
    except Exception as e:
        print(f"❌ 获取视频信息失败: {e}")
        sys.exit(1)

    if not video_resources:
        print("❌ 未找到可下载的视频资源")
        sys.exit(1)

    unique_resources = deduplicate_resources(video_resources)
    unique_resources.sort(key=lambda r: r.height, reverse=True)

    print(f"\n✅ 视频标题: {info.title}")
    print(f"   作者: {info.author}")
    print(f"   时长: {info.duration_str}")
    print(f"\n可选画质 ({len(unique_resources)} 个):\n")

    for i, r in enumerate(unique_resources):
        size_str = format_size(r.size_bytes)
        label = r.label.replace("视频-", "")
        print(f"  [{i+1}] {label} ({r.width}x{r.height}) - {size_str}")

    print("\n[0] 退出\n")

    while True:
        try:
            choice = input("请选择画质编号: ").strip()
            idx = int(choice)
            if idx == 0:
                print("已退出")
                sys.exit(0)
            if 1 <= idx <= len(unique_resources):
                break
            print(f"请输入 1-{len(unique_resources)} 之间的数字")
        except ValueError:
            print("请输入数字")

    selected = unique_resources[idx - 1]
    print(f"\n✅ 已选择: {selected.label} ({selected.width}x{selected.height})")

    filename = f"{video_info.date_str}_{video_info.author}_{video_info.title[:30]}_{selected.label.replace('视频-', '')}.mp4"
    filename = sanitize_filename(filename)
    filepath = Path(output_dir) / filename

    print(f"📥 开始下载到: {filepath}")
    ok = await download_file(selected.urls[0], str(filepath))

    if ok:
        stat = filepath.stat()
        print(f"✅ 下载完成: {format_size(stat.st_size)}")
        print(f"FILE:{filepath}")
    else:
        print("❌ 下载失败")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())