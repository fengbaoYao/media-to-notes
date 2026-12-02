#!/usr/bin/env python3.11
"""抖音合集（collection / series）批量下载器。

原理（2026-10-12 实测）：
  1) 任一剧集页面的 aweme/detail 里带 mix_info → mix_id 就是 series_id（合集 = series）
  2) 合集列表接口：/aweme/v1/web/series/aweme/?series_id=..&cursor=0&count=20
     - 网页自己只会请求 cursor=0&count=6（预览 6 集），不会翻页
     - 裸 fetch（不带签名）→ status_code=5，被拒
     - 正确做法：在页面上下文里用 window.byted_acrawler.frontierSign({url}) 给 URL 签名，
       再把签名参数拼回 URL 后用 fetch(credentials:'include') 取，可自由游标翻页
  3) 响应里的 aweme_list[*].video.bit_rate 自带播放地址 → 无需逐集打开视频页即可下载

用法:
  # 列全集（不下载）
  python3.11 douyin_collection.py --list "https://www.douyin.com/video/<任一集id>"
  # 下载全集（默认最高画质）
  python3.11 douyin_collection.py --download "<URL>" --out "/path/to/dir"
  # 只下前 3 集 / 指定范围
  python3.11 douyin_collection.py --download "<URL>" --out DIR --to 3
  python3.11 douyin_collection.py --download "<URL>" --out DIR --from 10 --to 20
  # 指定画质上限（height 像素）
  python3.11 douyin_collection.py --download "<URL>" --out DIR --max-height 1080
"""
import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, '/root/.hermes')
from video_download.platforms.douyin import DouYinDownloader  # noqa: E402
from video_download.playwright_manager import PlaywrightManager  # noqa: E402
from video_download.downloader import download_file  # noqa: E402

STATE_FILE = os.environ.get('DOUYIN_STATE_FILE', '/root/.hermes/video_download/douyin_state.json')

SIGN_JS = """async ([template, cursor, count]) => {
    const build = (u, c, n) => u
        .replace(/cursor=\\d+/, 'cursor=' + c)
        .replace(/count=\\d+/, 'count=' + n);
    let url = build(template, cursor, count);
    const report = {sig_ok: false};
    try {
        const sig = window.byted_acrawler.frontierSign({url: url});
        if (sig && typeof sig === 'object') {
            const parts = [];
            for (const [k, v] of Object.entries(sig)) {
                if (typeof v === 'string' && v) parts.push(k + '=' + encodeURIComponent(v));
            }
            if (parts.length) { url = url + '&' + parts.join('&'); report.sig_ok = true; }
        }
    } catch (e) { report.sig_err = String(e); }
    try {
        const r = await fetch(url, {credentials: 'include'});
        const j = await r.json();
        report.status = j.status_code;
        report.has_more = j.has_more;
        report.max_cursor = j.max_cursor;
        report.list = j.aweme_list || [];
        report.n = report.list.length;
    } catch (e) { report.fetch_err = String(e); }
    return report;
}"""


def sanitize(name: str, limit: int = 60) -> str:
    name = re.sub(r'[\\/:*?"<>|\n\r\t]', '_', name).strip()
    name = re.sub(r'\s+', ' ', name)
    return name[:limit] or 'untitled'


async def resolve_mix(video_url: str) -> dict:
    """从任一剧集页拿到 mix_info（mix_id = series_id）。"""
    async with DouYinDownloader(state_file=STATE_FILE) as dl:
        info = await dl.get_video_info(video_url)
    # get_video_info 只回结构化字段，这里再抓一次原始 detail 取 mix_info
    mgr = PlaywrightManager(state_file=STATE_FILE)
    await mgr.connect()
    page = await mgr.new_page()
    caught = {}

    async def on_resp(resp):
        if 'aweme/detail' in resp.url and 'aweme_id' in resp.url:
            try:
                caught['t'] = await resp.text()
            except Exception:  # noqa: BLE001
                pass

    page.on('response', on_resp)
    await page.goto(video_url, wait_until='domcontentloaded', timeout=60000)
    for _ in range(24):
        await asyncio.sleep(0.5)
        if caught:
            break
    mix = {}
    if caught:
        aweme = json.loads(caught['t']).get('aweme_detail', {}) or {}
        mix = aweme.get('mix_info') or {}
    await page.close()
    await mgr.disconnect()
    return {'info': info, 'mix': mix}


async def fetch_episodes(mix_id: str, video_url: str, page_size: int = 20, verbose=True):
    """签名 + 翻页，取回合集全部剧集（含视频地址）。"""
    mgr = PlaywrightManager(state_file=STATE_FILE)
    await mgr.connect()
    page = await mgr.new_page()
    template = {'url': None}

    def on_req(req):
        if '/series/aweme/' in req.url and template['url'] is None:
            template['url'] = req.url

    page.on('request', on_req)
    await page.goto(video_url, wait_until='domcontentloaded', timeout=60000)
    for _ in range(30):
        await asyncio.sleep(0.5)
        if template['url']:
            break
    if not template['url']:
        # 页面没发这个请求时，自己拼一个（再交给页面签名）
        template['url'] = (
            'https://www.douyin.com/aweme/v1/web/series/aweme/'
            '?device_platform=webapp&aid=6383&channel=channel_pc_web'
            f'&series_id={mix_id}&cursor=0&count=6'
            '&pc_client_type=1&version_code=170400&version_name=17.4.0&cookie_enabled=true'
            '&browser_language=zh-CN&browser_platform=MacIntel'
            '&browser_name=Chrome&browser_version=131.0.0.0')

    items, cursor = {}, 0
    for i in range(1, 30):
        r = await page.evaluate(SIGN_JS, [template['url'], cursor, page_size])
        if r.get('status') != 0 or not r.get('n'):
            if verbose:
                print(f'[warn] 第{i}轮 cursor={cursor} status={r.get("status")} '
                      f'err={r.get("fetch_err") or r.get("sig_err")}', flush=True)
            break
        new = 0
        for a in r['list']:
            aid = str(a.get('aweme_id'))
            if aid not in items:
                new += 1
            items[aid] = a
        if verbose:
            print(f'  第{i}轮 cursor={cursor} 返回={r["n"]} 新增={new} 累计={len(items)} '
                  f'has_more={r.get("has_more")}', flush=True)
        if not r.get('has_more'):
            break
        nxt = r.get('max_cursor')
        cursor = nxt if (nxt and nxt != cursor) else cursor + (r['n'] or page_size)
        await asyncio.sleep(1.0)
    await page.close()
    await mgr.disconnect()
    return list(items.values())


def pick_best(aweme: dict, max_height: int = 0) -> dict:
    v = aweme.get('video') or {}
    cands = []
    for br in (v.get('bit_rate') or []):
        pa = br.get('play_addr') or {}
        if pa.get('url_list'):
            cands.append({
                'url': pa['url_list'][0],
                'width': pa.get('width') or 0,
                'height': pa.get('height') or 0,
                'size': pa.get('data_size') or 0,
                'gear': br.get('gear_name') or '',
            })
    if not cands:
        pa = v.get('play_addr') or {}
        if pa.get('url_list'):
            cands.append({'url': pa['url_list'][0], 'width': pa.get('width') or 0,
                          'height': pa.get('height') or 0, 'size': pa.get('data_size') or 0,
                          'gear': 'play_addr'})
    if max_height:
        limited = [c for c in cands if 0 < c['height'] <= max_height]
        cands = limited or cands
    return max(cands, key=lambda c: (c['height'], c['size'])) if cands else {}


async def cmd_list(args):
    r = await resolve_mix(args.url)
    mix = r['mix']
    if not mix:
        print('✗ 该视频不属于任何合集（无 mix_info）')
        return 1
    mix_id = mix.get('mix_id')
    name = mix.get('mix_name') or ''
    total = (mix.get('statis') or {}).get('updated_to_episode')
    print(f"合集：{name}  series_id={mix_id}  官方集数={total}")
    eps = await fetch_episodes(mix_id, args.url)
    print(f"\n共取到 {len(eps)} 集：")
    for i, a in enumerate(eps, 1):
        b = pick_best(a)
        dur = ((a.get('video') or {}).get('duration') or 0) // 1000
        print(f"  {i:02d}. {a.get('aweme_id')}  {(a.get('desc') or '').split('#')[0].strip()[:36]:36s} "
              f"{b.get('width')}x{b.get('height')} {round(b.get('size', 0)/1048576, 1)}MB {dur//60}:{dur%60:02d}")
    out = Path(args.manifest or '/root/.hermes/tmp/collection_manifest.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'mix_id': mix_id, 'mix_name': name, 'episodes': eps},
                              ensure_ascii=False), encoding='utf-8')
    print(f'\n清单已存: {out}')
    return 0


async def cmd_download(args):
    r = await resolve_mix(args.url)
    mix = r['mix']
    if not mix:
        print('✗ 该视频不属于任何合集（无 mix_info）')
        return 1
    mix_id, name = mix.get('mix_id'), mix.get('mix_name') or 'collection'
    eps = await fetch_episodes(mix_id, args.url)
    if not eps:
        print('✗ 未取到剧集')
        return 1
    lo = args.start or 1
    hi = args.to or len(eps)
    target = Path(args.out) / sanitize(name, 40) if args.out else Path('.')
    target.mkdir(parents=True, exist_ok=True)
    os.chmod(target, 0o755)
    print(f"\n下载 {name}：第 {lo}~{hi} 集（共 {len(eps)}）→ {target}")
    ok = fail = skip = 0
    for i, a in enumerate(eps, 1):
        if i < lo or i > hi:
            continue
        b = pick_best(a, args.max_height)
        if not b:
            print(f'  [{i:02d}] 无可用地址，跳过')
            fail += 1
            continue
        title = sanitize((a.get('desc') or '').split('#')[0].strip() or f'ep{i:02d}', 50)
        ext = '.mp4'
        fn = f'{i:02d}_{title}_{b["height"]}p{ext}'
        path = target / fn
        if path.exists() and path.stat().st_size > 1024:
            print(f'  [{i:02d}] 已存在，跳过 {fn}')
            skip += 1
            continue
        print(f'  [{i:02d}] {b["width"]}x{b["height"]} {round(b.get("size",0)/1048576,1)}MB → {fn}', flush=True)
        for u in [b['url']]:
            got = await download_file(u, str(path))
            if got:
                os.chmod(path, 0o644)
                ok += 1
            else:
                fail += 1
                print(f'        ✗ 下载失败')
            break
    print(f'\n完成：成功 {ok}、跳过 {skip}、失败 {fail}')
    return 0


def main():
    os.umask(0o022)
    p = argparse.ArgumentParser(description='抖音合集批量下载')
    p.add_argument('--list', dest='list_only', action='store_true', help='只列剧集')
    p.add_argument('--download', dest='download', action='store_true', help='下载剧集')
    p.add_argument('url', help='合集中任一剧集的抖音 URL')
    p.add_argument('--out', help='输出目录（会在其下建合集名子目录）')
    p.add_argument('--manifest', help='清单 JSON 输出路径')
    p.add_argument('--from', dest='start', type=int, help='起始集号（1 起）')
    p.add_argument('--to', type=int, help='结束集号')
    p.add_argument('--max-height', type=int, default=0, help='画质高度上限，如 1080')
    args = p.parse_args()
    if args.list_only:
        sys.exit(asyncio.run(cmd_list(args)))
    if args.download:
        sys.exit(asyncio.run(cmd_download(args)))
    p.print_help()


if __name__ == '__main__':
    main()
