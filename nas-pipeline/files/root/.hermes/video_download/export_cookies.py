#!/usr/bin/env python3
"""
导出抖音登录态 (storage_state) 供 NAS Docker 容器使用。
运行后自动打开浏览器到抖音，扫码登录成功后自动导出 cookies。

支持两种模式：
  1. 默认模式：启动 Playwright 浏览器（有界面），扫码登录后导出
  2. CDP 模式：连接已有 Chrome（端口 9222），如已登录则直接导出

用法:
  python3 export_cookies.py                     # 默认模式，扫码登录
  python3 export_cookies.py --cdp               # CDP 模式，连接已有 Chrome
  python3 export_cookies.py --cdp --cdp-url http://127.0.0.1:9222
  python3 export_cookies.py -o state.json       # 指定输出路径
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("请先安装 playwright: pip install playwright && playwright install chromium")
    sys.exit(1)

DEFAULT_OUTPUT = Path.home() / ".hermes" / "video_download" / "douyin_state.json"

DOUYIN_URL = "https://www.douyin.com/"
LOGIN_COOKIES = {"sessionid", "sessionid_ss", "sid_guard", "sid_tt", "passport_csrf_token", "passport_auth_status", "ttwid"}
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
window.chrome = {runtime: {}};
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
"""


async def _has_login_cookies(context, domain: str = "douyin.com") -> bool:
    cookies = await context.cookies()
    douyin = [c for c in cookies if domain in c.get("domain", "")]
    found = {c["name"] for c in douyin}
    matched = found & LOGIN_COOKIES
    has_strong = bool(matched & {"sessionid", "sid_guard", "passport_csrf_token"})
    has_ttwid = "ttwid" in found
    has_passport = "passport_csrf_token" in found
    if has_strong:
        return True
    if has_ttwid and has_passport:
        return True
    return False


async def _wait_for_login(page, context, timeout: int = 180):
    for i in range(timeout):
        await asyncio.sleep(1)
        if await _has_login_cookies(context):
            return True
        if i > 0 and i % 30 == 0:
            print(f"  ... 已等待 {i} 秒，请在浏览器中扫码登录")
    return False


async def _save_state(context, output_path: Path):
    await asyncio.sleep(2)
    await context.storage_state(path=str(output_path))
    cookies = await context.cookies(DOUYIN_URL)
    all_cookies = await context.cookies()
    douyin = [c for c in all_cookies if "douyin" in c.get("domain", "")]
    login_found = [c for c in douyin if c["name"] in LOGIN_COOKIES]

    print(f"\n已导出到: {output_path}")
    print(f"  总 cookies: {len(all_cookies)}")
    print(f"  抖音 cookies: {len(douyin)}")
    print(f"  登录态: {', '.join(sorted(c['name'] for c in login_found))}")
    print(f"\n可将此文件挂载到 NAS Docker 容器中使用")


async def export_standalone(output_path: Path):
    print("正在启动浏览器（有界面）...")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=UA,
        )
        await context.add_init_script(STEALTH_JS)

        page = await context.new_page()

        print("正在打开抖音...")
        await page.goto(DOUYIN_URL, wait_until="domcontentloaded", timeout=30000)

        if await _has_login_cookies(context):
            print("检测到已登录状态")
        else:
            title = await page.title()
            if "验证" in title:
                print("检测到验证码页面，请在浏览器中完成验证")

            print("\n" + "=" * 50)
            print("  请在浏览器中扫码登录抖音")
            print("  登录成功后将自动检测并导出")
            print("=" * 50 + "\n")

            if not await _wait_for_login(page, context):
                print("\n等待超时（3分钟），请重试")
                await browser.close()
                sys.exit(1)

        await _save_state(context, output_path)
        await browser.close()


async def export_cdp(output_path: Path, cdp_url: str):
    print(f"正在连接 Chrome (CDP {cdp_url})...")
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(cdp_url)
        except Exception as e:
            print(f"连接失败: {e}")
            print("请先启动 Chrome: bash ~/.hermes/start-chrome-debug.sh")
            print("或指定地址: --cdp-url http://127.0.0.1:9222")
            sys.exit(1)

        context = browser.contexts[0] if browser.contexts else await browser.new_context()

        if await _has_login_cookies(context):
            print("检测到已登录状态")
            page = await context.new_page()
            await page.goto(DOUYIN_URL, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(3)

            if await _has_login_cookies(context):
                await _save_state(context, output_path)
                await page.close()
                return
            print("登录态不完整，需要重新扫码")

        print("\n" + "=" * 50)
        print("  请在 Chrome 窗口中扫码登录抖音")
        print("  登录成功后将自动检测并导出")
        print("=" * 50 + "\n")

        page = await context.new_page()
        await page.goto(DOUYIN_URL, wait_until="domcontentloaded", timeout=30000)

        if not await _wait_for_login(page, context):
            print("\n等待超时")
            sys.exit(1)

        await _save_state(context, output_path)


def main():
    parser = argparse.ArgumentParser(description="导出抖音登录态")
    parser.add_argument("--cdp", action="store_true", help="使用 CDP 连接已有 Chrome")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222", help="CDP 地址 (默认 http://127.0.0.1:9222)")
    parser.add_argument("-o", "--output", default=str(DEFAULT_OUTPUT), help="输出文件路径")
    args = parser.parse_args()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if args.cdp:
        asyncio.run(export_cdp(output_path, args.cdp_url))
    else:
        asyncio.run(export_standalone(output_path))


if __name__ == "__main__":
    main()