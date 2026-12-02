#!/usr/bin/env python3
"""
调试版：打印页面所有请求，找出视频 URL
"""
import asyncio
import sys
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ playwright 未安装")
    sys.exit(1)


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 demo_debug.py <抖音链接>")
        sys.exit(1)

    share_url = sys.argv[1]

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        print("✅ 已连接 Chrome")

        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await context.new_page()

        # 拦截所有包含 video/byted/douyin 的请求
        video_requests = []

        async def handle_request(request):
            url = request.url
            if any(kw in url.lower() for kw in ["video", "mp4", "m3u8", "byted", "douyin", "amemv", "vod"]):
                print(f"📡 请求: {url[:150]}")

        async def handle_response(response):
            url = response.url
            if any(kw in url.lower() for kw in ["video", "mp4", "m3u8", "byted", "douyin", "amemv", "vod"]):
                print(f"📥 响应: {url[:150]} [HTTP {response.status}]")
                video_requests.append(url)

        page.on("request", handle_request)
        page.on("response", handle_response)

        print(f"📄 打开: {share_url}")
        try:
            await page.goto(share_url, wait_until="load", timeout=30000)
        except:
            pass
        print(f"   当前URL: {page.url}")

        # 等待一段时间看网络活动
        print("\n⏳ 等待 8 秒观察网络请求...")
        await asyncio.sleep(8)

        # 打印页面中 video 标签的情况
        video_info = await page.evaluate("""() => {
            const videos = document.querySelectorAll('video');
            return Array.from(videos).map(v => ({
                src: v.src,
                currentSrc: v.currentSrc,
                duration: v.duration,
                readyState: v.readyState,
                parent: v.parentElement ? v.parentElement.className : 'unknown',
                attributes: Array.from(v.attributes).map(a => ({name: a.name, value: a.value.substring(0, 100)}))
            }));
        }""")
        print(f"\n📺 页面 video 标签数量: {len(video_info)}")
        for i, v in enumerate(video_info):
            print(f"   [{i}] src={v['src'][:100] if v['src'] else 'None'}")
            print(f"       currentSrc={v['currentSrc'][:100] if v['currentSrc'] else 'None'}")
            print(f"       duration={v['duration']:.1f}s, readyState={v['readyState']}")
            print(f"       parent={v['parent']}")

        # 打印找到的视频 URL
        print(f"\n🎬 找到 {len(video_requests)} 个相关请求:")
        for url in set(video_requests):
            print(f"   {url[:200]}")

        await page.close()
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
