#!/usr/bin/env python3
"""
分析抖音 API 响应中所有可下载的内容
"""
import asyncio
import sys
import json
import re

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ playwright 未安装")
    sys.exit(1)


def decode_addr(addr: str) -> str:
    if not addr:
        return ""
    return addr.replace("\\u002F", "/").replace("\\u003A", ":").replace("\\u0026", "&")


def find_downloadable(obj, path="", results=None):
    if results is None:
        results = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_path = f"{path}.{k}" if path else k
            if isinstance(v, str) and v and any(
                x in k.lower() for x in
                ['url', 'addr', 'list', 'cover', 'image', 'thumb', 'avatar', 'music', 'audio']
            ):
                if v.startswith("http") or "obj/" in v or ".mp4" in v or ".jpg" in v or ".jpeg" in v or ".png" in v or ".m3u8" in v or ".mp3" in v:
                    results.append((new_path, k, v[:200]))
            elif isinstance(v, (dict, list)):
                find_downloadable(v, new_path, results)
    elif isinstance(obj, list):
        for i, item in enumerate(obj[:3]):
            find_downloadable(item, f"{path}[{i}]", results)
    return results


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 demo_downloadable.py <抖音链接>")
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

            # 找所有可下载的 URL
            all_urls = find_downloadable(aweme)

            print(f"\n{'='*70}")
            print(f"📦 抖音可下载内容清单（共 {len(all_urls)} 项）")
            print(f"{'='*70}\n")

            # 按类型分组
            video_urls = []
            image_urls = []
            audio_urls = []
            cover_urls = []
            other_urls = []

            for path, key, url in all_urls:
                if any(x in url for x in ['.mp4', 'video/', 'play_addr', 'douyinvod', 'v26-dy', 'v3-dy', 'zjcdn']):
                    if '.mp4' in url or 'video/' in url or 'play_addr' in path:
                        video_urls.append((path, key, url))
                        continue
                if any(x in url for x in ['.jpg', '.jpeg', '.png', '.webp', 'image/', 'cover', 'thumb']):
                    if 'avatar' not in url.lower():
                        image_urls.append((path, key, url))
                        continue
                if any(x in url for x in ['.mp3', 'audio/', 'music/']):
                    audio_urls.append((path, key, url))
                    continue
                if 'avatar' in url.lower():
                    continue
                other_urls.append((path, key, url))

            print("🎬 【视频】")
            for i, (path, key, url) in enumerate(video_urls[:5]):
                print(f"  [{i+1}] {path}")
                print(f"      [{key}] {url[:150]}")
                print()

            print("🖼️ 【图片/封面】")
            for i, (path, key, url) in enumerate(image_urls[:5]):
                print(f"  [{i+1}] {path}")
                print(f"      [{key}] {url[:150]}")
                print()

            if audio_urls:
                print("🎵 【音频/音乐】")
                for i, (path, key, url) in enumerate(audio_urls[:3]):
                    print(f"  [{i+1}] {path}")
                    print(f"      [{key}] {url[:150]}")
                    print()

            if other_urls:
                print("📄 【其他】")
                for i, (path, key, url) in enumerate(other_urls[:5]):
                    print(f"  [{i+1}] {path}")
                    print(f"      [{key}] {url[:150]}")
                    print()

            # 专门看 video 对象下的所有地址
            video_obj = aweme.get("video", {})
            print(f"\n{'='*70}")
            print(f"📋 video 对象完整 URL 列表")
            print(f"{'='*70}")
            for k, v in video_obj.items():
                if isinstance(v, str) and v.startswith("http"):
                    print(f"  {k}:")
                    print(f"      {v[:200]}")
                elif isinstance(v, list) and v and isinstance(v[0], str):
                    print(f"  {k}: (list[{len(v)}])")
                    for item in v[:2]:
                        print(f"      {item[:200]}")

            # bit_rate 详细信息
            bit_rates = video_obj.get("bit_rate", [])
            print(f"\n📋 bit_rate 详情（共 {len(bit_rates)} 个比特率）:")
            for i, br in enumerate(bit_rates[:5]):
                play_addr = br.get("play_addr", {})
                urls = play_addr.get("url_list", [])
                if urls:
                    print(f"  [{i}] {br.get('bit_rate', 'N/A')}bps, {br.get('gear_name', 'N/A')}")
                    print(f"      分辨率: {br.get('play_addr', {}).get('width')}x{br.get('play_addr', {}).get('height')}")
                    print(f"      URL: {urls[0][:120]}")

            # download_addr（下载地址，通常无水印）
            download_addr = video_obj.get("download_addr", {})
            if download_addr:
                print(f"\n📋 download_addr（下载专用，通常无水印）:")
                d_urls = download_addr.get("url_list", [])
                for u in d_urls[:2]:
                    print(f"  {u[:150]}")

            # cover 封面
            cover = video_obj.get("cover", {})
            if cover:
                print(f"\n📋 video.cover 封面图:")
                for k, v in cover.items():
                    if isinstance(v, str) and v.startswith("http"):
                        print(f"  {k}: {v[:150]}")

            # origin_cover
            origin_cover = video_obj.get("origin_cover", {})
            if origin_cover:
                print(f"\n📋 video.origin_cover 原始封面:")
                for k, v in origin_cover.items():
                    if isinstance(v, str) and v.startswith("http"):
                        print(f"  {k}: {v[:150]}")

            # dynamic_cover
            dynamic_cover = video_obj.get("dynamic_cover", {})
            if dynamic_cover:
                print(f"\n📋 video.dynamic_cover 动态封面:")
                for k, v in dynamic_cover.items():
                    if isinstance(v, str) and v.startswith("http"):
                        print(f"  {k}: {v[:150]}")

            # music
            music = aweme.get("music", {})
            print(f"\n🎵 music 对象:")
            for k, v in music.items():
                if isinstance(v, str) and v.startswith("http"):
                    print(f"  {k}: {v[:150]}")

            # images（图集帖子）
            images = aweme.get("images", [])
            if images:
                print(f"\n🖼️ 图集 images（共 {len(images)} 张）:")
                for i, img in enumerate(images[:3]):
                    url_list = img.get("url_list", [])
                    if url_list:
                        print(f"  [{i}] {url_list[0][:150]}")


if __name__ == "__main__":
    asyncio.run(main())
