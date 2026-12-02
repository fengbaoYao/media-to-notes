#!/usr/bin/env python3
"""
抖音 Cookie 刷新脚本 (macOS)
===============================
用 Safari 登录抖音，导出 cookies 供 NAS 下载使用。
当 Playwright 的 export_cookies.py 不可用或用户偏好 Safari 时使用。

用法:
  python3 refresh_douyin_cookies.py
  python3 refresh_douyin_cookies.py --output ./douyin_state.json
  python3 refresh_douyin_cookies.py --no-scp   # 不推送NAS

流程:
  1. 打开 Safari 跳转到 douyin.com (用户手动扫码/登录)
  2. 登录完成后按 Enter 继续
  3. 从 Safari 导出 cookies 并保存
  4. 可选: 自动 scp 到 NAS

依赖:
  pip3 install browser-cookie3
  首次使用需在 系统设置 > 隐私与安全性 > 自动化 中授权终端
"""

import json
import os
import sys
import time
import subprocess
from pathlib import Path
from datetime import datetime

# ============ 配置 ============
DEFAULT_OUTPUT = Path.home() / ".hermes" / "video_download" / "douyin_state.json"
NAS_HOST = os.environ.get("NAS_HOST", "your-nas-ip")
NAS_USER = "root"
NAS_PATH = "/root/.hermes/video_download/douyin_state.json"
LOGIN_COOKIES = {"sessionid", "sessionid_ss", "sid_guard", "sid_tt",
                 "passport_csrf_token", "passport_auth_status", "ttwid"}
# ==============================


def open_safari(url: str):
    """用 Safari 打开抖音"""
    print(f"🌐 正在打开 Safari: {url}")
    subprocess.run(["open", "-a", "Safari", url], check=True)


def extract_safari_cookies(domain: str = "douyin.com") -> list[dict]:
    """从 Safari 提取 cookies，转换为 Playwright storage_state 格式"""
    try:
        import browser_cookie3
    except ImportError:
        print("❌ 需要安装 browser-cookie3: pip3 install browser-cookie3")
        sys.exit(1)

    print(f"🔍 正在从 Safari 提取 cookies (domain={domain})...")
    try:
        cookies = browser_cookie3.safari(domain_name=domain)
    except Exception as e:
        print(f"❌ 读取 Safari cookies 失败: {e}")
        print("   请确保 Safari 已打开且已登录抖音")
        sys.exit(1)

    result = []
    for c in cookies:
        entry = {
            "name": c.name,
            "value": c.value,
            "domain": c.domain,
            "path": c.path or "/",
            "expires": float(c.expires) if c.expires else 9999999999.0,
            "httpOnly": c.has_nonstandard_attr("httponly"),
            "secure": getattr(c, "secure", False),
            "sameSite": "Lax",
        }
        result.append(entry)
    return result


def check_login_cookies(cookies: list[dict]) -> bool:
    names = {c["name"] for c in cookies}
    found = names & LOGIN_COOKIES
    has_strong = bool(found & {"sessionid", "sid_guard", "passport_csrf_token"})
    has_ttwid = "ttwid" in names
    has_passport = "passport_csrf_token" in names
    douyin_count = len([c for c in cookies if 'douyin' in c.get('domain', '')])
    print(f"  抖音 cookies: {douyin_count} 个")
    if found:
        print(f"  登录态: {', '.join(sorted(found))}")
    if not has_strong and not (has_ttwid and has_passport):
        return False
    return True


def save_state(cookies: list[dict], output_path: Path):
    state = {"cookies": cookies, "origins": []}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    size = output_path.stat().st_size
    print(f"✅ 已保存: {output_path} ({size / 1024:.0f} KB)")


def scp_to_nas(local_path: Path):
    print(f"📡 正在推送至 NAS ({NAS_HOST})...")
    cmd = ["scp", str(local_path), f"{NAS_USER}@{NAS_HOST}:{NAS_PATH}"]
    try:
        subprocess.run(cmd, check=True, timeout=30)
        print(f"✅ 已推送至 NAS")
    except subprocess.TimeoutExpired:
        print("⚠️  scp 超时，请手动复制")
    except subprocess.CalledProcessError as e:
        print(f"⚠️  scp 失败 ({e.returncode})，手动: scp {local_path} {NAS_USER}@{NAS_HOST}:{NAS_PATH}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="刷新抖音 Cookie (macOS, Safari)")
    parser.add_argument("-o", "--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--no-scp", action="store_true", help="不推送NAS")
    parser.add_argument("--force", action="store_true", help="无完整登录态也保存")
    args = parser.parse_args()

    output_path = Path(args.output)
    print("=" * 50)
    print("  抖音 Cookie 刷新工具 (macOS, Safari)")
    print("=" * 50)
    open_safari("https://www.douyin.com/")
    print("\n📌 请在 Safari 中扫码或登录抖音，完成后按 Enter 继续...")
    try:
        input("   ➜ ")
    except (EOFError, KeyboardInterrupt):
        print("\n已取消")
        sys.exit(1)

    time.sleep(2)
    cookies = extract_safari_cookies()
    douyin_cookies = [c for c in cookies if "douyin" in c.get("domain", "")]
    if not douyin_cookies:
        print("❌ 未找到任何抖音 cookies")
        sys.exit(1)

    if not check_login_cookies(douyin_cookies) and not args.force:
        print("\n⚠️  登录态不完整，加 --force 强制保存")
        if input("   强制保存? (y/N): ").lower() != "y":
            sys.exit(1)

    save_state(cookies, output_path)
    print(f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    if not args.no_scp:
        print()
        scp_to_nas(output_path)

    print("\n🎉 完成！NAS 可用新 cookies 下载抖音视频。")


if __name__ == "__main__":
    main()
