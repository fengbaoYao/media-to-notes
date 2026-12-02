#!/usr/bin/env python3.11
"""下载抖音图文（图集）全部图片。

用法:
  python3.11 douyin_download_images.py <抖音URL> <输出目录>

说明:
  - 抖音图文帖（/note/ 链接）在 PC 网页不触发 aweme/detail 接口，
    需把 URL 换成 https://www.douyin.com/video/<id> 才能抓到接口 JSON。
  - url_list       = 无水印原图（webp，分辨率略低）
  - download_url_list = 带作者水印的下载版（分辨率更高）
  两套都会下载：无水印版放根目录，带水印版放 带水印版/ 子目录。
"""
import asyncio, json, os, sys
from pathlib import Path

sys.path.insert(0, '/root/.hermes/workflows')
sys.path.insert(0, '/root/.hermes')
from video_download.platforms.douyin import DouYinDownloader
from video_download.downloader import download_file

URL = sys.argv[1]
OUT = Path(sys.argv[2])


async def main():
    os.umask(0o022)
    state_file = '/root/.hermes/video_download/douyin_state.json'
    async with DouYinDownloader(state_file=state_file) as dl:
        page = await dl._manager.new_page()
        raw = {}
        done = asyncio.Event()

        async def on_resp(r):
            if 'aweme/detail' in r.url and 'aweme_id' in r.url:
                try:
                    raw['text'] = await r.text()
                except Exception:
                    pass
                done.set()

        page.on('response', on_resp)
        await page.goto(URL, wait_until='domcontentloaded', timeout=60000)
        try:
            await asyncio.wait_for(done.wait(), timeout=25)
        except asyncio.TimeoutError:
            pass
        await page.close()
        if 'text' not in raw:
            raise SystemExit('could not capture aweme/detail API')

        aweme = json.loads(raw['text']).get('aweme_detail', {})
        images = aweme.get('images') or []
        title = aweme.get('desc', '')
        author = (aweme.get('author') or {}).get('nickname', 'unknown')
        print(f'[info] title={title}')
        print(f'[info] author={author} images={len(images)}')
        Path('/tmp/last_aweme_detail.json').write_text(raw['text'], encoding='utf-8')
        if not images:
            raise SystemExit('no images in this post (是视频不是图文)')

        OUT.mkdir(parents=True, exist_ok=True)
        os.chmod(OUT, 0o755)

        async def grab(urls, folder, ext, tag):
            folder.mkdir(parents=True, exist_ok=True)
            os.chmod(folder, 0o755)
            ok = 0
            for i, u in enumerate(urls, 1):
                dest = folder / f'{i:02d}.{ext}'
                if await download_file(u, str(dest)):
                    os.chmod(dest, 0o644)
                    ok += 1
                    print(f'  [{tag}] {i}/{len(urls)} -> {dest.name} '
                          f'({dest.stat().st_size/1024:.0f}KB)', flush=True)
                else:
                    print(f'  [{tag}] {i}/{len(urls)} FAILED', flush=True)
            return ok

        clean = [img['url_list'][0] for img in images if img.get('url_list')]
        marked = [img['download_url_list'][0] for img in images
                  if img.get('download_url_list')]
        n1 = await grab(clean, OUT, 'webp', '无水印')
        n2 = await grab(marked, OUT / '带水印版', 'webp', '带水印')
        print(f'[done] 无水印 {n1}/{len(clean)} | 带水印 {n2}/{len(marked)} -> {OUT}')


asyncio.run(main())
