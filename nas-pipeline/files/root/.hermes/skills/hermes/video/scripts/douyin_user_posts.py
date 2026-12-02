#!/usr/bin/env python3.11
"""抖音「某作者的全部作品」批量下载器。

原理（复用 douyin_collection.py 的签名套路）：
  1) 任一作品页面 aweme/detail 里带 author.sec_uid（作者唯一标识）
  2) 作品列表接口：/aweme/v1/web/aweme/post/?sec_user_id=<sec_uid>&max_cursor=<n>&count=20
     - 裸 fetch 会被拒（status_code=5），必须在页面上下文用
       window.byted_acrawler.frontierSign({url}) 给 URL 附加签名再 fetch
  3) 响应 aweme_list[*].video.bit_rate[*].play_addr 自带各档播放地址，直接下

用法:
  python3.11 douyin_user_posts.py --list "<任一作品URL>"
  python3.11 douyin_user_posts.py --download "<URL>" --out DIR [--max-height 1080] [--from 1 --to N]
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
        .replace(/max_cursor=\\d+/, 'max_cursor=' + c)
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


async def resolve_author(video_url: str) -> dict:
    """从作品页 aweme/detail 里取作者 sec_uid / nickname。"""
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
    for _ in range(30):
        await asyncio.sleep(0.5)
        if caught:
            break
    author = {}
    if caught:
        aweme = json.loads(caught['t']).get('aweme_detail', {}) or {}
        author = aweme.get('author') or {}
    await page.close()
    await mgr.disconnect()
    return author


async def fetch_posts(sec_uid: str, video_url: str, page_size: int = 20, verbose: bool = True):
    """签名 + 翻页，取回该作者全部作品（含视频地址）。"""
    mgr = PlaywrightManager(state_file=STATE_FILE)
    await mgr.connect()
    page = await mgr.new_page()
    template = {'url': None}

    def on_req(req):
        if '/aweme/post/' in req.url and template['url'] is None:
            template['url'] = req.url

    page.on('request', on_req)
    await page.goto(video_url, wait_until='domcontentloaded', timeout=60000)
    for _ in range(30):
        await asyncio.sleep(0.5)
        if template['url']:
            break
    await asyncio.sleep(2)
    if not template['url']:
        template['url'] = (
            'https://www.douyin.com/aweme/v1/web/aweme/post/'
            '?device_platform=webapp&aid=6383&channel=channel_pc_web'
            f'&sec_user_id={sec_uid}&max_cursor=0&count=6'
            '&locate_item_id=&locate_query=false&show_live_replay_strategy=1'
            '&need_time_list=1&time_list_query=0&whale_cut_token=&cut_version=1'
            '&count_hot_history=&pc_client_type=1&version_code=170400'
            '&version_name=17.4.0&cookie_enabled=true&screen_width=1920&screen_height=1080'
            '&browser_language=zh-CN&browser_platform=MacIntel'
            '&browser_name=Chrome&browser_version=131.0.0.0')

    items, cursor = {}, 0
    for i in range(1, 60):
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


def ordered(posts):
    """按发布时间升序（连载顺序），同时间按 aweme_id。"""
    return sorted(posts, key=lambda a: (a.get('create_time') or 0, str(a.get('aweme_id'))))


async def cmd_list(args):
    author = await resolve_author(args.url)
    if not author:
        print('✗ 未取到作者信息（aweme/detail 未捕获）')
        return 1
    sec_uid = author.get('sec_uid')
    name = author.get('nickname') or ''
    print(f"作者：{name}  sec_uid={sec_uid}  粉丝={author.get('follower_count')}")
    posts = ordered(await fetch_posts(sec_uid, args.url))
    print(f"\n共取到 {len(posts)} 个作品：")
    for i, a in enumerate(posts, 1):
        b = pick_best(a)
        dur = ((a.get('video') or {}).get('duration') or 0) // 1000
        desc = (a.get('desc') or '').replace('\n', ' ')[:40]
        print(f"  {i:03d}. {a.get('aweme_id')}  {desc:40s} "
              f"{b.get('width')}x{b.get('height')} {round(b.get('size', 0)/1048576, 1)}MB {dur//60}:{dur%60:02d}")
    out = Path(args.manifest or '/root/.hermes/tmp/user_posts_manifest.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'author': name, 'sec_uid': sec_uid, 'posts': posts},
                              ensure_ascii=False), encoding='utf-8')
    print(f'\n清单已存: {out}')
    return 0


async def cmd_download(args):
    author = await resolve_author(args.url)
    if not author:
        print('✗ 未取到作者信息')
        return 1
    sec_uid, name = author.get('sec_uid'), author.get('nickname') or 'author'
    posts = ordered(await fetch_posts(sec_uid, args.url))
    if not posts:
        print('✗ 未取到作品')
        return 1
    lo = args.start or 1
    hi = args.to or len(posts)
    target = Path(args.out) / sanitize(name, 40) if args.out else Path('.')
    target.mkdir(parents=True, exist_ok=True)
    os.chmod(target, 0o755)
    print(f'\n下载 {name}：第 {lo}~{hi} 个（共 {len(posts)}）→ {target}', flush=True)
    ok = fail = skip = 0
    for i, a in enumerate(posts, 1):
        if i < lo or i > hi:
            continue
        b = pick_best(a, args.max_height)
        if not b:
            print(f'  [{i:03d}] 无可用地址，跳过')
            fail += 1
            continue
        desc = (a.get('desc') or '').split('#')[0].replace('\n', ' ').strip() or f'item{i:03d}'
        fn = f'{i:03d}_{sanitize(desc, 50)}_{b["height"]}p.mp4'
        path = target / fn
        if path.exists() and path.stat().st_size > 1024:
            print(f'  [{i:03d}] 已存在，跳过 {fn}', flush=True)
            skip += 1
            continue
        print(f'  [{i:03d}] {b["width"]}x{b["height"]} {round(b.get("size",0)/1048576,1)}MB → {fn}', flush=True)
        got = await download_file(b['url'], str(path))
        if got:
            os.chmod(path, 0o644)
            ok += 1
        else:
            fail += 1
            print('        ✗ 下载失败', flush=True)
    print(f'\n完成：成功 {ok}、跳过 {skip}、失败 {fail}')
    return 0


def main():
    os.umask(0o022)
    p = argparse.ArgumentParser()
    p.add_argument('--list', dest='list_only', action='store_true')
    p.add_argument('--download', dest='download', action='store_true')
    p.add_argument('url')
    p.add_argument('--out')
    p.add_argument('--manifest')
    p.add_argument('--from', dest='start', type=int)
    p.add_argument('--to', type=int)
    p.add_argument('--max-height', type=int, default=0)
    args = p.parse_args()
    if args.list_only:
        raise SystemExit(asyncio.run(cmd_list(args)))
    if args.download:
        raise SystemExit(asyncio.run(cmd_download(args)))
    p.print_help()
    raise SystemExit(2)


if __name__ == '__main__':
    main()
