#!/usr/bin/env python3.11
"""把浏览器里的 Cookie 头转成 Playwright storage_state（小红书/抖音通用）。

用法:
  python3.11 xhs_make_state.py --cookie "a1=xxx; web_session=yyy; ..." [--out /root/.hermes/xhs_state.json]
  python3.11 xhs_make_state.py --curl-file /tmp/xhs.curl          # 直接喂 DevTools 的 Copy as cURL

说明:
  - 从 Cookie 头里拆出 name=value，domain 固定 .xiaohongshu.com（可用 --domain 改）
  - 生成的是 Playwright storage_state，浏览器上下文直接 storage_state= 加载
  - 只写本地文件，权限 600；不打印 cookie 值
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path


def parse_cookie_header(raw: str):
    pairs = {}
    for part in raw.split(';'):
        part = part.strip()
        if not part or '=' not in part:
            continue
        k, v = part.split('=', 1)
        pairs[k.strip()] = v.strip()
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cookie', help='Cookie 头原文')
    ap.add_argument('--curl-file', help='包含 curl 命令的文件（DevTools Copy as cURL）')
    ap.add_argument('--out', default='/root/.hermes/xhs_state.json')
    ap.add_argument('--domain', default='.xiaohongshu.com')
    a = ap.parse_args()

    raw = a.cookie or ''
    if not raw and a.curl_file:
        txt = Path(a.curl_file).read_text(encoding='utf-8', errors='replace')
        m = re.search(r"-H\s+'cookie:\s*([^']+)'", txt, re.I) or \
            re.search(r'-H\s+"cookie:\s*([^"]+)"', txt, re.I) or \
            re.search(r"cookie:\s*([^\n\r]+)", txt, re.I)
        if not m:
            print('✗ 没在 curl 文件里找到 cookie 头')
            return 2
        raw = m.group(1)
    if not raw:
        print('✗ 需要 --cookie 或 --curl-file')
        return 2

    pairs = parse_cookie_header(raw)
    if 'web_session' not in pairs:
        print(f'⚠️  没看到 web_session（共 {len(pairs)} 个 cookie）。小红书登录态通常必须包含 web_session，'
              '请确认是在「已登录」的小红书页面复制的。')
    cookies = [{
        'name': k, 'value': v, 'domain': a.domain, 'path': '/',
        'expires': -1, 'httpOnly': False, 'secure': True, 'sameSite': 'Lax',
    } for k, v in pairs.items()]
    state = {'cookies': cookies, 'origins': []}
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    os.chmod(out, 0o600)
    print(f'✓ 已写入 {out}：{len(pairs)} 个 cookie，包含 web_session={"是" if "web_session" in pairs else "否"}')
    return 0


if __name__ == '__main__':
    os.umask(0o077)
    sys.exit(main())
