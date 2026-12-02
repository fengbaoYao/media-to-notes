#!/usr/bin/env python3
"""
深入分析 aweme/detail API 响应，找到视频 URL
"""
import asyncio
import sys
import re
import json

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ playwright 未安装")
    sys.exit(1)


def decode_addr(addr: str) -> str:
    if not addr:
        return ""
    return addr.replace("\\u002F", "/").replace("\\u003A", ":").replace("\\u0026", "&")


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 demo_api.py <抖音链接>")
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
            url = response.url
            if "aweme/detail" in url and "aweme_id" in url:
                print(f"🎯 捕获 aweme/detail 响应 ({response.status})")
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
        await asyncio.sleep(5)

        await page.close()
        await browser.close()

        if aweme_detail_response:
            try:
                data = json.loads(aweme_detail_response)
            except:
                print("❌ 无法解析 JSON")
                return

            aweme = data.get("aweme_detail", {})
            video = aweme.get("video", {})

            print("\n📋 video 对象直接字段:")
            for k in list(video.keys())[:20]:
                v = video[k]
                if isinstance(v, str):
                    print(f"   {k}: {v[:100]}")
                elif isinstance(v, list):
                    print(f"   {k}: list[{len(v)}]")
                elif isinstance(v, dict):
                    print(f"   {k}: dict[{len(v)}]")
                else:
                    print(f"   {k}: {type(v).__name__} = {str(v)[:60]}")

            # 找 play_addr
            print("\n🎬 查找 play_addr:")
            play_addr = video.get("play_addr", {})
            if play_addr:
                print(f"   play_addr 字段: {list(play_addr.keys()) if isinstance(play_addr, dict) else type(play_addr)}")
                if isinstance(play_addr, dict):
                    url_list = play_addr.get("url_list", [])
                    print(f"   play_addr.url_list 数量: {len(url_list)}")
                    if url_list:
                        print(f"   第一个URL: {url_list[0][:200]}")

            # 找 video.play_addr
            print("\n🎬 查找 video.play_addr:")
            if "play_addr" in video:
                pa = video["play_addr"]
                if isinstance(pa, dict):
                    urls = pa.get("url_list", [])
                    print(f"   url_list: {len(urls)} URLs")
                    for u in urls[:3]:
                        print(f"      {u[:200]}")

            # 找 video.url_list
            print("\n🎬 查找 video.url_list:")
            if "url_list" in video:
                urls = video["url_list"]
                print(f"   url_list: {len(urls)} URLs")
                for u in urls[:3]:
                    print(f"      {u[:200]}")

            # 找 video比特率中的 URL
            print("\n🎬 查找 bit_rate 中的视频 URL:")
            bit_rates = video.get("bit_rate", [])
            for i, br in enumerate(bit_rates[:3]):
                br_info = br.get("play_addr", {})
                if br_info:
                    urls = br_info.get("url_list", [])
                    if urls:
                        print(f"   bit_rate[{i}].play_addr.url_list[0]: {urls[0][:200]}")

        else:
            print("❌ 未捕获到 aweme/detail 响应")


if __name__ == "__main__":
    asyncio.run(main())
