#!/usr/bin/env python3
"""
完整版：Playwright + 已登录 Chrome → 拦截 API → 提取视频 URL → 下载
"""
import asyncio
import httpx
import sys
import json
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ playwright 未安装")
    sys.exit(1)


def decode_addr(addr: str) -> str:
    if not addr:
        return ""
    return addr.replace("\\u002F", "/").replace("\\u003A", ":").replace("\\u0026", "&")


async def download_video(url: str, output_path: str):
    print(f"📥 下载: {url[:100]}...")
    try:
        total = 0
        downloaded = 0
        async with httpx.AsyncClient(follow_redirects=True, timeout=120.0) as client:
            async with client.stream("GET", url, headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                "Referer": "https://www.douyin.com/",
            }) as response:
                if response.status_code != 200:
                    print(f"❌ HTTP {response.status_code}")
                    return False
                total = int(response.headers.get("content-length", 0))
                with open(output_path, "wb") as f:
                    async for chunk in response.aiter_bytes(chunk_size=65536):
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total:
                            print(f"\r    {downloaded/1024/1024:.1f}/{total/1024/1024:.1f} MB", end="", flush=True)
        print()
        size = Path(output_path).st_size / 1024 / 1024
        print(f"✅ 下载完成: {size:.1f} MB")
        return True
    except Exception as e:
        print(f"❌ 下载失败: {e}")
        return False


async def extract_video_url(browser, url: str) -> str:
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

    print(f"📄 打开: {url}")
    try:
        await page.goto(url, wait_until="load", timeout=30000)
    except:
        pass

    print("⏳ 等待 API 响应...")
    for _ in range(20):  # 最多等 10 秒
        await asyncio.sleep(0.5)
        if aweme_detail_response:
            break

    await page.close()

    if not aweme_detail_response:
        print("❌ 未捕获到 aweme/detail 响应")
        return None

    try:
        data = json.loads(aweme_detail_response)
    except:
        print("❌ 无法解析 API 响应")
        return None

    aweme = data.get("aweme_detail", {})
    video = aweme.get("video", {})

    # 优先取 play_addr.url_list[0]
    play_addr = video.get("play_addr", {})
    if isinstance(play_addr, dict):
        url_list = play_addr.get("url_list", [])
        if url_list and url_list[0]:
            video_url = decode_addr(url_list[0])
            print(f"✅ 提取到视频 URL (play_addr)")
            return video_url

    # 备选：bit_rate[0].play_addr.url_list[0]
    bit_rates = video.get("bit_rate", [])
    for br in bit_rates:
        if isinstance(br, dict):
            pa = br.get("play_addr", {})
            if isinstance(pa, dict):
                urls = pa.get("url_list", [])
                if urls and urls[0]:
                    video_url = decode_addr(urls[0])
                    print(f"✅ 提取到视频 URL (bit_rate)")
                    return video_url

    print("❌ 未在 API 响应中找到视频 URL")
    return None


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 demo_douyin.py <抖音链接> [输出路径]")
        print("示例: python3 demo_douyin.py https://v.douyin.com/xxxxx")
        sys.exit(1)

    share_url = sys.argv[1]
    if len(sys.argv) >= 3:
        output_path = Path(sys.argv[2])
    else:
        output_path = Path.home() / "Downloads" / "douyin_download.mp4"

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        if not browser:
            print("❌ 无法连接 Chrome")
            return

        video_url = await extract_video_url(browser, share_url)
        await browser.close()

        if not video_url:
            return

        print(f"\n📺 视频 URL:\n{video_url[:200]}\n")

        success = await download_video(video_url, str(output_path))
        if success:
            # 验证文件
            stat_result = Path(output_path).stat()
            print(f"📦 文件大小: {stat_result.st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    asyncio.run(main())
