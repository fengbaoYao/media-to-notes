#!/usr/bin/env python3
"""
Unified Video Pipeline — download + transcribe in one workflow.

Merges douyin-download and video-transcribe into a single pipeline.
Supports interactive quality selection (via --list-qualities + --select-quality)
for both NAS/Docker and macOS environments.

Usage:
    # Full pipeline (auto-quality)
    video_pipeline.py <抖音链接>

    # Full pipeline with quality selection
    video_pipeline.py <抖音链接> --quality 1080p

    # Interactive: list qualities (for AI agent's clarify tool)
    video_pipeline.py --list-qualities <抖音链接>

    # Interactive: download with selected quality index
    video_pipeline.py --select-quality <抖音链接> <index>

    # Download only (no transcribe)
    video_pipeline.py <抖音链接> --no-transcribe

    # Transcribe existing video only
    video_pipeline.py --transcribe-only <视频路径>

    # Interactive download + auto-transcribe (for clarify flow)
    video_pipeline.py --select-quality <抖音链接> <index> --transcribe
"""

import argparse
import asyncio
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, List

# ============================================================
# Paths (auto-detect platform)
# ============================================================

IS_MACOS = platform.system() == "Darwin"
IS_NAS = not IS_MACOS

if IS_MACOS:
    DATA_ROOT = Path.home() / ".hermes"
    NOTES_DIR = Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/Ai和我的学习笔记/视频"
    DOWNLOAD_DIR = Path.home() / "Downloads"
    PYTHON_BIN = "/opt/homebrew/bin/python3"
    TRANSCRIBE_SCRIPT = DATA_ROOT / "skills" / "hermes" / "video-transcribe" / "scripts" / "transcribe.py"
    VIDEO_DOWNLOAD_DIR = DATA_ROOT / "video_download"
else:
    DATA_ROOT = Path(os.environ.get("HERMES_DATA_ROOT", "/root/.hermes"))
    NOTES_DIR = Path("/home/your-user/笔记/视频转写工作区")
    DOWNLOAD_DIR = DATA_ROOT / "downloads"
    PYTHON_BIN = "/usr/bin/python3.11"
    TRANSCRIBE_SCRIPT = "/root/.hermes/skills/hermes/video-transcribe/scripts/transcribe_nas.py"
    VIDEO_DOWNLOAD_DIR = DATA_ROOT / "video_download"

# ============================================================
# sys.path: 基于 __file__ 相对路径找 video_download 模块
# 绝对不能用 HERMES_DATA_ROOT 来构造 import 路径
#（HERMES_DATA_ROOT 指向笔记目录，不含 video_download）
# ============================================================
_SCRIPT_DIR = Path(__file__).resolve().parent
_HERMES_ROOT = _SCRIPT_DIR.parent          # /root/.hermes 或 ~/.hermes
_VIDEO_DL_DIR = _HERMES_ROOT / "video_download"

sys.path.insert(0, str(_HERMES_ROOT))
sys.path.insert(0, str(_VIDEO_DL_DIR))

from video_download.platforms.douyin import DouYinDownloader
from video_download.downloader import download_file, fetch_sizes
from video_download.models import ResourceType
from video_download.utils import deduplicate_resources, format_size, sanitize_filename


def log(step: str, message: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] [{step}] {message}", flush=True)


# ============================================================
# Quality listing (for clarify / interactive selection)
# ============================================================

def _quality_label(res) -> str:
    """Human-readable quality label."""
    h = res.height or 0
    if h >= 2160:
        suffix = "4K"
    elif h >= 1440:
        suffix = "2K"
    elif h >= 1080:
        suffix = "1080p"
    elif h >= 720:
        suffix = "720p"
    elif h >= 540:
        suffix = "540p"
    else:
        suffix = f"{h}p"
    return f"{suffix} ({res.width}x{res.height})"


async def list_qualities(url: str) -> dict:
    """Fetch video info and return available quality options as JSON."""
    log("解析", f"解析链接: {url}")

    async with DouYinDownloader(state_file=str(DATA_ROOT / "video_download" / "douyin_state.json")) as dl:
        info = await dl.get_video_info(url)

        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)

        options = []
        for i, v in enumerate(videos):
            options.append({
                "index": i + 1,
                "label": _quality_label(v),
                "raw_label": v.label,
                "width": v.width,
                "height": v.height,
                "size_mb": round(v.size_mb, 1) if v.size_bytes > 0 else 0,
                "field_path": v.field_path,
            })

        return {
            "success": True,
            "title": info.title,
            "author": info.author,
            "duration": info.duration_str,
            "options": options,
        }


# ============================================================
# Download
# ============================================================

async def download_video(url: str, quality_index: Optional[int] = None,
                         quality_name: Optional[str] = None) -> dict:
    """Download a Douyin video.

    Args:
        url: Douyin share URL
        quality_index: 1-based index from --list-qualities output
        quality_name: Named quality (1080p, 4k, 720p, wf, best)

    Returns:
        dict with download metadata
    """
    log("下载", f"解析链接: {url}")

    async with DouYinDownloader(state_file=str(DATA_ROOT / "video_download" / "douyin_state.json")) as dl:
        info = await dl.get_video_info(url)

        videos = [r for r in info.resources if r.type == ResourceType.VIDEO]
        await fetch_sizes(videos)
        videos = deduplicate_resources(videos)
        videos.sort(key=lambda r: r.height, reverse=True)

        if not videos:
            raise Exception("未找到可下载的视频资源")

        # Select quality
        if quality_index is not None:
            if quality_index < 1 or quality_index > len(videos):
                raise Exception(f"画质索引无效: {quality_index}，可选范围 1-{len(videos)}")
            target = videos[quality_index - 1]
        elif quality_name:
            target = _select_by_name(videos, quality_name)
        else:
            target = videos[0]  # best

        log("下载", f"标题: {info.title[:60]}")
        log("下载", f"作者: {info.author}")
        log("下载", f"画质: {target.label} ({target.width}x{target.height})"
            f"{' ' + format_size(target.size_bytes) if target.size_bytes > 0 else ''}")

        # Generate filename
        filename = f"{info.date_str}_{sanitize_filename(info.author)}_{sanitize_filename(info.title)}.mp4"
        filepath = DOWNLOAD_DIR / filename

        log("下载", f"开始下载 → {filepath.name}")
        start = time.time()
        ok = await download_file(target.urls[0], str(filepath))
        elapsed = time.time() - start

        if not ok:
            raise Exception(f"下载失败")

        size = format_size(filepath.stat().st_size)
        log("下载", f"✅ 下载完成: {size} ({elapsed:.0f}秒)")

        # Fix 0000 perms from background processes (umask issue)
        os.chmod(filepath, 0o644)

        return {
            "path": str(filepath),
            "title": info.title,
            "author": info.author,
            "aweme_id": info.aweme_id,
            "date": info.date_str,
            "quality": target.label,
            "resolution": f"{target.width}x{target.height}",
            "size": size,
            "duration_ms": info.duration_ms,
        }


def _select_by_name(videos, quality_name: str):
    """Select a video resource by named quality."""
    q = quality_name.lower()
    if q == "4k":
        return videos[0]
    elif q == "1080p":
        return next((v for v in videos if v.height == 1080), videos[0])
    elif q == "720p":
        return next((v for v in videos if v.height == 720), videos[0])
    elif q == "wf":
        return next((v for v in videos if v.field_path == "download_addr"), videos[0])
    else:
        return videos[0]


# ============================================================
# Transcribe
# ============================================================

def do_transcribe(video_path: str, output_dir: Optional[str] = None,
                  model_name: str = "medium") -> dict:
    """Call transcribe script, return result dict."""
    script_path = str(TRANSCRIBE_SCRIPT)
    if not os.path.exists(script_path):
        raise Exception(f"转写脚本不存在: {script_path}")

    cmd = [PYTHON_BIN, script_path, video_path]
    if output_dir:
        cmd.append(output_dir)

    log("转写", f"启动: {Path(video_path).name}")
    log("转写", f"命令: {' '.join(cmd)}")

    env = {
        **os.environ,
        "HF_HOME": "/root/.hermes/whisper-models/models",
        "WHISPER_MODEL": model_name,
        "WHISPER_LANGUAGE": os.environ.get("WHISPER_LANGUAGE", "zh"),
    }

    start = time.time()
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=18000, env=env)

    stdout = result.stdout
    stderr = result.stderr

    if stdout:
        print(stdout)
    if stderr and result.returncode != 0:
        print(stderr, file=sys.stderr)

    elapsed = time.time() - start
    success = result.returncode == 0

    if success:
        log("转写", f"✅ 转写完成 ({elapsed:.0f}秒)")
    else:
        log("转写", f"❌ 转写失败 (code={result.returncode})")

    return {
        "success": success,
        "elapsed_sec": round(elapsed, 1),
        "stdout": stdout[-2000:] if stdout else "",
        "stderr": stderr[-1000:] if stderr else "",
    }


def move_video_to_notes(video_path: str, video_name: str, notes_subdir: Path) -> str:
    """Move video file into the notes output directory."""
    video_path = Path(video_path)
    dest = notes_subdir / f"{video_name}_视频{video_path.suffix}"
    if video_path.resolve() != dest.resolve():
        try:
            shutil.move(str(video_path), str(dest))
            log("整理", f"📦 视频已移动: {dest.name}")
            return str(dest)
        except Exception as e:
            log("整理", f"⚠️ 视频移动失败: {e}")
    return str(video_path)


# ============================================================
# Main flow
# ============================================================

async def do_full_pipeline(share_url: str, quality: Optional[str] = None,
                           model_name: str = "medium",
                           quality_index: Optional[int] = None):
    """Full download → transcribe pipeline."""
    log("开始", "=" * 50)
    log("开始", f"🎬 视频下载+转写")
    log("开始", f"链接: {share_url}")
    log("开始", "=" * 50)

    total_start = time.time()
    result = {"success": False, "download": None, "transcribe": None}

    # Step 1: Download
    try:
        video_info = await download_video(share_url, quality_index=quality_index, quality_name=quality)
        result["download"] = video_info
    except Exception as e:
        log("错误", f"下载失败: {e}")
        result["error"] = f"下载失败: {e}"
        _print_json(result)
        return

    video_path = video_info["path"]

    # Step 2: Transcribe (don't pre-create dir; transcribe_nas.py computes its own output path)
    try:
        transcribe_result = do_transcribe(video_path, model_name=model_name)
        result["transcribe"] = transcribe_result
        result["success"] = transcribe_result["success"]
    except Exception as e:
        log("错误", f"转写失败: {e}")
        transcribe_result = do_transcribe(video_path, model_name=model_name)
        result["transcribe"] = transcribe_result
        result["success"] = transcribe_result["success"]

    total_elapsed = time.time() - total_start
    log("完成", f"总耗时: {total_elapsed:.0f}秒")
    log("完成", f"📁 输出目录: 见上方转写日志")

    _print_json(result)

    # 转写完成 → 立即同步到七牛云（不用等 cron）
    if result.get("success") and result.get("transcribe", {}).get("success"):
        log("同步", "📤 同步笔记到七牛云...")
        sync_result = subprocess.run(["/usr/local/bin/sync-notes.sh"],
                                    capture_output=True, text=True)
        if sync_result.returncode == 0:
            log("同步", "✅ 同步完成")
        else:
            log("同步", f"⚠️ 同步失败: {sync_result.stderr[-500:]}")


async def do_download_only(share_url: str, quality: Optional[str] = None,
                           quality_index: Optional[int] = None):
    """Download only, no transcribe."""
    log("开始", "=" * 50)
    log("开始", f"🎬 视频下载（仅下载）")
    log("开始", f"链接: {share_url}")
    log("开始", "=" * 50)

    try:
        video_info = await download_video(share_url, quality_index=quality_index, quality_name=quality)
        result = {"success": True, "download": video_info}
        log("完成", f"✅ 仅下载完成")
        log("完成", f"📁 视频路径: {video_info['path']}")
        _print_json(result)
    except Exception as e:
        log("错误", f"下载失败: {e}")
        _print_json({"success": False, "error": str(e)})


async def do_transcribe_only(video_path: str, model_name: str = "medium"):
    """Transcribe existing video."""
    log("转写", f"仅转写模式: {video_path}")
    result = do_transcribe(video_path, model_name=model_name)
    _print_json({"success": result["success"], "transcribe": result})

    # 转写完成 → 立即同步到七牛云
    if result.get("success"):
        log("同步", "📤 同步笔记到七牛云...")
        sync_result = subprocess.run(["/usr/local/bin/sync-notes.sh"],
                                    capture_output=True, text=True)
        if sync_result.returncode == 0:
            log("同步", "✅ 同步完成")
        else:
            log("同步", f"⚠️ 同步失败: {sync_result.stderr[-500:]}")


def _print_json(data: dict):
    print("JSON_START")
    print(json.dumps(data, ensure_ascii=False))
    print("JSON_END")


# ============================================================
# CLI
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="统一视频工作流 — 下载+转写一站完成，支持交互选画质",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
模式:
  (默认)              下载+转写，自动选最高画质
  --quality / -q      指定画质名称
  --list-qualities    列出可用画质（供 clarify 工具使用）
  --select-quality    按索引选择画质后下载+转写
  --no-transcribe     仅下载
  --transcribe-only   仅转写已有视频

示例:
  %(prog)s <抖音链接>
  %(prog)s <抖音链接> --quality 1080p
  %(prog)s --list-qualities <抖音链接>          ← AI agent 调用
  %(prog)s --select-quality <抖音链接> 2          ← clarify 选择后
  %(prog)s <抖音链接> --no-transcribe
  %(prog)s --transcribe-only /path/to/video.mp4
        """,
    )
    parser.add_argument("url", nargs="?", help="抖音分享链接或视频路径")
    parser.add_argument("--quality", "-q", default=None,
                        choices=["best", "4k", "1080p", "720p", "wf"],
                        help="画质名称（默认自动最高）")
    parser.add_argument("--model", "-m", default="large-v3",
                        choices=["large-v3", "medium", "small", "base", "tiny"],
                        help="转写模型（默认 large-v3）")
    parser.add_argument("--no-transcribe", action="store_true", help="仅下载，不转写")
    parser.add_argument("--transcribe-only", metavar="VIDEO_PATH", help="仅转写已有视频")
    parser.add_argument("--list-qualities", metavar="URL", help="列出可用画质选项（JSON 格式）")
    parser.add_argument("--select-quality", nargs=2, metavar=("URL", "INDEX"),
                        help="按索引选择画质并下载")

    args = parser.parse_args()

    # Mode: list qualities
    if args.list_qualities:
        result = asyncio.run(list_qualities(args.list_qualities))
        print(json.dumps(result, ensure_ascii=False))
        return

    # Mode: select quality by index
    if args.select_quality:
        url, idx_str = args.select_quality
        idx = int(idx_str)
        if args.no_transcribe:
            asyncio.run(do_download_only(url, quality_index=idx))
        else:
            asyncio.run(do_full_pipeline(url, quality_index=idx, model_name=args.model))
        return

    # Mode: transcribe only
    if args.transcribe_only:
        asyncio.run(do_transcribe_only(args.transcribe_only, args.model))
        return

    # Mode: download only
    if args.url and args.no_transcribe:
        asyncio.run(do_download_only(args.url, args.quality))
        return

    # Mode: full pipeline
    if args.url:
        asyncio.run(do_full_pipeline(args.url, args.quality, args.model))
        return

    parser.print_help()


if __name__ == "__main__":
    main()
