#!/usr/bin/env python3.11
"""小红书视频下载（需登录态 state）。

用法:
  python3.11 xhs_download.py --note "<笔记URL或id>" [--out DIR] [--probe]
  python3.11 xhs_download.py --collection "<合集URL>" --list        # 列出合集内笔记
  python3.11 xhs_download.py --collection "<合集URL>" --download --out DIR [--limit N]

原理:
  /explore/<noteId> 页面 SSR 的 window.__INITIAL_STATE__.note.noteDetailMap[noteId].note.video
  → media.stream.h264[0].masterUrl（或 originVideoKey → sns-video-bd.xhscdn.com/<key>）
  合集页 /collection/item/<id> 渲染出 /explore/<noteId> 链接（需登录）
"""
import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path

from playwright.async_api import async_playwright

STATE = '/root/.hermes/xhs_state.json'
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

EXTRACT_JS = """() => {
    const s = window.__INITIAL_STATE__ || {};
    const map = (s.note && s.note.noteDetailMap) || {};
    const keys = Object.keys(map);
    if (!keys.length) return {ok: false, reason: 'no noteDetailMap'};
    const note = map[keys[0]] && map[keys[0]].note;
    if (!note) return {ok: false, reason: 'no note'};
    const v = note.video || {};
    const st = (v.media && v.media.stream) || {};
    const pick = (arr) => (arr && arr.length ? (arr[0].masterUrl || arr[0].backupUrls?.[0] || '') : '');
    return {
        ok: true,
        noteId: note.noteId,
        type: note.type,
        title: note.title || '',
        desc: (note.desc || '').slice(0, 120),
        duration: (v.capa && v.capa.duration) || 0,
        width: (v.capa && v.capa.width) || 0,
        height: (v.capa && v.capa.height) || 0,
        h264: pick(st.h264), h265: pick(st.h265), av1: pick(st.av1),
        originKey: (v.consumer && v.consumer.originVideoKey) || '',
        streamKeys: Object.keys(st),
        images: (note.imageList || []).length
    };
}"""


async def new_ctx(p):
    b = await p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
    kwargs = dict(user_agent=UA, viewport={'width': 1440, 'height': 900},
                  locale='zh-CN', timezone_id='Asia/Shanghai')
    if Path(STATE).exists():
        kwargs['storage_state'] = STATE
    ctx = await b.new_context(**kwargs)
    return b, ctx


async def wait_render(page, need_ids=False, timeout=30):
    for _ in range(timeout):
        await asyncio.sleep(1)
        if need_ids:
            html = await page.content()
            if re.search(r'/explore/[0-9a-f]{24}', html):
                return True
        else:
            n = await page.evaluate("() => (document.body.innerText||'').length")
            if n > 40:
                return True
    return False


async def read_note(page, url):
    await page.goto(url, wait_until='domcontentloaded', timeout=60000)
    await asyncio.sleep(6)
    for _ in range(10):
        info = await page.evaluate(EXTRACT_JS)
        if info.get('ok'):
            return info
        await asyncio.sleep(2)
    return info


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--note')
    ap.add_argument('--collection')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--download', action='store_true')
    ap.add_argument('--out', default='/root/.hermes/downloads')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--probe', action='store_true', help='只取直链并试下前 1MB')
    a = ap.parse_args()

    async with async_playwright() as p:
        b, ctx = await new_ctx(p)
        page = await ctx.new_page()

        if a.note:
            url = a.note if a.note.startswith('http') else f'https://www.xiaohongshu.com/explore/{a.note}'
            info = await read_note(page, url)
            print(json.dumps(info, ensure_ascii=False, indent=1))
            if info.get('ok') and (a.probe or a.download):
                u = info.get('h264') or info.get('h265') or ''
                if not u and info.get('originKey'):
                    u = f"https://sns-video-bd.xhscdn.com/{info['originKey']}"
                print('直链:', u[:150])
                if a.probe and u:
                    out = '/root/.hermes/tmp/xhs_probe_head.bin'
                    code = os.system(
                        f'curl -sS -r 0-1048576 -m 60 -A "Mozilla/5.0" -e https://www.xiaohongshu.com/ '
                        f'-o "{out}" -w "HTTP %{{http_code}} 下载 %{{size_download}} 字节\\n" "{u}"')
                    print('试下结果 exit=', code, '文件大小=', os.path.getsize(out) if os.path.exists(out) else 0)
            await b.close()
            return 0

        if a.collection:
            await page.goto(a.collection, wait_until='domcontentloaded', timeout=60000)
            ok = await wait_render(page, need_ids=True, timeout=40)
            html = await page.content()
            ids = []
            for m in re.finditer(r'/explore/([0-9a-f]{24})', html):
                if m.group(1) not in ids:
                    ids.append(m.group(1))
            print(f'渲染={"OK" if ok else "FAIL"} 合集内笔记 {len(ids)} 个')
            for i in ids[:40]:
                print('   ', i)
            if a.download and ids:
                Path(a.out).mkdir(parents=True, exist_ok=True)
                todo = ids[:a.limit] if a.limit else ids
                for i, nid in enumerate(todo, 1):
                    info = await read_note(page, f'https://www.xiaohongshu.com/explore/{nid}')
                    if not info.get('ok'):
                        print(f'[{i}] {nid} 解析失败: {info}')
                        continue
                    u = info.get('h264') or info.get('h265') or ''
                    if not u and info.get('originKey'):
                        u = f"https://sns-video-bd.xhscdn.com/{info['originKey']}"
                    title = re.sub(r'[\\/:*?"<>|\n]', '_', info.get('title') or nid)[:50]
                    fn = f'{i:02d}_{title}_{info.get("height")}p.mp4'
                    path = Path(a.out) / fn
                    print(f'[{i}] {title} {info.get("width")}x{info.get("height")} {info.get("duration")}s → {fn}')
                    rc = os.system(
                        f'curl -sS -m 3600 -A "Mozilla/5.0" -e https://www.xiaohongshu.com/ -o "{path}" "{u}"')
                    if rc == 0 and path.exists() and path.stat().st_size > 10240:
                        os.chmod(path, 0o644)
                        print('    ✓', round(path.stat().st_size / 1048576, 1), 'MB')
                    else:
                        print('    ✗ 失败')
            await b.close()
            return 0

        ap.print_help()
        await b.close()
        return 2


if __name__ == '__main__':
    os.umask(0o022)
    sys.exit(asyncio.run(main()))
