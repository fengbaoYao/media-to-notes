#!/usr/bin/env python3
"""
从 aweme/detail API 响应中提取视频元数据（标题、描述等）
"""
import asyncio
import sys
import json

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ playwright 未安装")
    sys.exit(1)


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 demo_metadata.py <抖音链接>")
        sys.exit(1)

    share_url = sys.argv[1]

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        print("✅ 已连接 Chrome")

        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await context.new_page()

        aweme_detail_response = None

        async def handle_response(response):
            nonlocal aweme_detail_response
            if "aweme/detail" in response.url and "aweme_id" in response.url:
                try:
                    aweme_detail_response = await response.text()
                except:
                    pass

        page.on("response", handle_response)

        print(f"📄 打开: {share_url}")
        try:
            await page.goto(share_url, wait_until="load", timeout=30000)
        except:
            pass

        print("⏳ 等待 API 响应...")
        for _ in range(20):
            await asyncio.sleep(0.5)
            if aweme_detail_response:
                break

        await page.close()
        await browser.close()

        if aweme_detail_response:
            data = json.loads(aweme_detail_response)
            aweme = data.get("aweme_detail", {})

            print("\n" + "="*60)
            print("📋 视频元数据")
            print("="*60)

            # 核心字段
            print(f"\n【基本信息】")
            print(f"  aweme_id:    {aweme.get('aweme_id', 'N/A')}")
            print(f"  video_id:    {aweme.get('video_id', 'N/A')}")

            desc = aweme.get("desc", "")
            print(f"  desc(描述):  {desc[:100]}")

            author = aweme.get("author", {})
            print(f"  作者昵称:    {author.get('nickname', 'N/A')}")
            print(f"  作者uid:     {author.get('uid', 'N/A')}")

            video = aweme.get("video", {})
            print(f"\n【视频信息】")
            print(f"  duration:    {video.get('duration', 0) / 1000:.1f}s")
            print(f"  width:       {video.get('width')}")
            print(f"  height:      {video.get('height')}")
            print(f"  is_h265:     {video.get('is_h265')}")
            print(f"  has_watermark: {video.get('has_watermark')}")

            # 音乐信息
            music = aweme.get("music", {})
            print(f"\n【音乐】")
            print(f"  标题:        {music.get('title', 'N/A')}")
            print(f"  作者:        {music.get('author', 'N/A')}")

            # 统计数据
            statistics = aweme.get("statistics", {})
            print(f"\n【统计】")
            print(f"  点赞:        {statistics.get('digg_count', 'N/A')}")
            print(f"  评论:        {statistics.get('comment_count', 'N/A')}")
            print(f"  收藏:        {statistics.get('collect_count', 'N/A')}")
            print(f"  分享:        {statistics.get('share_count', 'N/A')}")

            # 创建时间
            create_time = aweme.get("create_time", 0)
            if create_time:
                import datetime
                dt = datetime.datetime.fromtimestamp(create_time)
                print(f"\n【时间】")
                print(f"  创建时间:    {dt.strftime('%Y-%m-%d %H:%M:%S')}")

            # 推荐用于文件名的字段
            print(f"\n【推荐文件名】")
            filename_candidates = []

            # 1. desc 字段（视频描述/标题）
            if desc:
                # 清理特殊字符
                clean_desc = desc[:50].strip()
                clean_desc = clean_desc.replace('/', '-').replace('\\', '-').replace('*', '-').replace('?', '？').replace('"', '"').replace('<', '《').replace('>', '》').replace('|', '-')
                filename_candidates.append(("desc", clean_desc))

            # 2. 视频ID
            video_id = video.get("video_id", aweme.get("aweme_id", ""))
            if video_id:
                filename_candidates.append(("video_id", video_id[:13]))

            print(f"  候选1 (desc):  {filename_candidates[0][1] if len(filename_candidates) > 0 else 'N/A'}")
            print(f"  候选2 (video_id): {filename_candidates[1][1] if len(filename_candidates) > 1 else 'N/A'}")


if __name__ == "__main__":
    asyncio.run(main())
