#!/usr/bin/env python3
"""
选择性下载 v2：报告各资源大小，用户选择后下载
"""
import asyncio
import httpx
import sys
import json

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ playwright 未安装")
    sys.exit(1)


def get_nested(data, *keys):
    """安全获取嵌套字典"""
    for k in keys:
        if isinstance(data, dict):
            data = data.get(k, {})
        else:
            return None
    return data


async def get_size(url: str) -> int:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.head(url)
            return int(response.headers.get("content-length", 0))
    except:
        return 0


async def download_file(url: str, output_path: str, desc: str = ""):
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
    return True


def clean_filename(name: str) -> str:
    if not name:
        return "untitled"
    name = name[:80].strip()
    for char in ['/', '\\', '*', '?', '"', '<', '>', '|', ':']:
        name = name.replace(char, '-')
    return name


async def main():
    if len(sys.argv) < 2:
        print("用法: python3 demo_selective.py <抖音链接>")
        sys.exit(1)

    share_url = sys.argv[1]
    output_dir = Path.home() / "Downloads" / "douyin_output"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 获取视频信息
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

    if not aweme_detail_response:
        print("❌ 未获取到视频信息")
        return

    data = json.loads(aweme_detail_response)
    aweme = data.get("aweme_detail", {})
    video = aweme.get("video", {})

    desc = aweme.get("desc", "")[:50]
    author = aweme.get("author", {}).get("nickname", "unknown")
    create_time = aweme.get("create_time", 0)
    date_str = "unknown"
    if create_time:
        import datetime
        date_str = datetime.datetime.fromtimestamp(create_time).strftime("%Y-%m-%d")
    base_name = f"{date_str}_{clean_filename(author)}_{clean_filename(desc)}"

    # 构建资源列表
    resources = []  # (index, name, urls, type, field)

    video_count = 0
    image_count = 0

    # --- 视频 bit_rate ---
    bit_rates = video.get("bit_rate", [])
    for i, br in enumerate(bit_rates):
        urls = get_nested(br, "play_addr", "url_list") or []
        if urls:
            w = get_nested(br, "play_addr", "width") or 0
            h = get_nested(br, "play_addr", "height") or 0
            gear = get_nested(br, "gear_name") or "?"
            name = f"视频-{gear}({w}x{h})"
            resources.append((len(resources)+1, name, urls, "video", f"bit_rate[{i}]"))
            video_count += 1

    # --- play_addr ---
    play_addr_urls = get_nested(video, "play_addr", "url_list") or []
    if play_addr_urls:
        resources.append((len(resources)+1, "视频-play_addr(备用)", play_addr_urls, "video", "play_addr"))

    # --- download_addr ---
    download_addr_urls = get_nested(video, "download_addr", "url_list") or []
    if download_addr_urls:
        resources.append((len(resources)+1, "视频-download_addr", download_addr_urls, "video", "download_addr"))

    # --- 原始封面 ---
    origin_cover_urls = get_nested(video, "origin_cover", "url_list") or []
    if origin_cover_urls:
        resources.append((len(resources)+1, "封面-原始封面", origin_cover_urls, "image", "origin_cover"))
        image_count += 1

    # --- 动态封面 ---
    dynamic_cover_urls = get_nested(video, "dynamic_cover", "url_list") or []
    if dynamic_cover_urls:
        resources.append((len(resources)+1, "封面-动态封面", dynamic_cover_urls, "image", "dynamic_cover"))
        image_count += 1

    # --- cover ---
    cover_urls = get_nested(video, "cover", "url_list") or []
    if cover_urls:
        resources.append((len(resources)+1, "封面-video.cover", cover_urls, "image", "cover"))
        image_count += 1

    # --- 章节图 ---
    chapter_list = aweme.get("chapter_list", [])
    if chapter_list:
        chapter_urls = [ch.get("url", "") for ch in chapter_list if ch.get("url")]
        if chapter_urls:
            resources.append((len(resources)+1, f"章节图-共{len(chapter_urls)}张", chapter_urls, "image_list", "chapter_list"))

    # --- 图集 ---
    images = aweme.get("images", [])
    if images:
        image_urls = []
        for img in images:
            urls = get_nested(img, "url_list") or []
            if urls:
                image_urls.append(urls[0])
        if image_urls:
            resources.append((len(resources)+1, f"图集-共{len(image_urls)}张", image_urls, "image_list", "images"))

    # 打印视频信息
    print(f"\n{'='*60}")
    print(f"📺 {desc}")
    print(f"👤 {author}  |  📅 {date_str}")
    print(f"{'='*60}\n")

    # 并行获取大小
    print("⏳ 获取各资源大小...")

    async def fetch_size(idx, name, urls):
        size = await get_size(urls[0])
        return idx, name, size

    tasks = [fetch_size(idx, name, urls) for idx, name, urls, *_ in resources]
    results = await asyncio.gather(*tasks)

    # 打印列表
    print(f"\n{'='*55}  资源列表  {'='*55}\n")
    for idx, name, size in results:
        if size > 0:
            size_str = f"{size/1024/1024:.1f} MB"
        else:
            size_str = "未知大小"
        print(f"  [{idx:2d}]  {name:<45s}  {size_str}")

    print(f"\n  [{len(resources)+1:2d}]  退出\n")

    # 用户选择
    sys.stdout.write("请输入编号下载（多个用逗号分隔）: ")
    sys.stdout.flush()
    choice_str = sys.stdin.readline().strip()

    if not choice_str or choice_str == str(len(resources)+1):
        print("已退出")
        return

    selected_idx = set()
    for c in choice_str.split(","):
        c = c.strip()
        if c.isdigit():
            selected_idx.add(int(c))

    # 下载
    for idx, name, urls, res_type, _ in resources:
        if idx not in selected_idx:
            continue

        if res_type == "video":
            print(f"\n📥 下载视频: {name}")
            filename = f"{base_name}_{name.split('-')[1].split('(')[0].strip()}.mp4"
            filepath = output_dir / filename
            await download_file(urls[0], str(filepath))
            print(f"✅ → {filepath.name}")

        elif res_type == "image":
            print(f"\n📥 下载图片: {name}")
            filename = f"{base_name}_{name.split('-')[1]}.jpg"
            filepath = output_dir / filename
            await download_file(urls[0], str(filepath))
            print(f"✅ → {filepath.name}")

        elif res_type == "image_list":
            print(f"\n📥 下载图片集: {name}")
            for i, url in enumerate(urls):
                filename = f"{base_name}_{name}_{i+1:02d}.jpg"
                filepath = output_dir / filename
                print(f"  [{i+1}/{len(urls)}] {filepath.name}", end=" ... ")
                await download_file(url, str(filepath))

    print(f"\n🎉 完成！保存目录: {output_dir}")


if __name__ == "__main__":
    from pathlib import Path
    asyncio.run(main())
