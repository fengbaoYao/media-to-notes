# video_download
"""
Hermes video download module.
Unified interface for downloading videos from Douyin/Bilibili/etc.

Supports two modes:
  - CDP mode: connect to existing Chrome (desktop, set CHROME_CDP_URL)
  - Headless mode: launch Chromium + storage_state (NAS Docker, default when state file exists)
"""
from .models import VideoInfo, Resource, ResourceType, VideoQuality
from .playwright_manager import PlaywrightManager
from .downloader import VideoDownloader, fetch_sizes, download_file
from .platforms.douyin import DouYinDownloader
from .utils import deduplicate_resources, clean_filename, sanitize_filename, format_size
from .exceptions import (
    VideoDownloadError,
    ChromeConnectionError,
    AwemeNotFoundError,
    ResourceNotFoundError,
    DownloadFailedError,
)

__all__ = [
    "VideoInfo",
    "Resource",
    "ResourceType",
    "VideoQuality",
    "PlaywrightManager",
    "DouYinDownloader",
    "VideoDownloader",
    "fetch_sizes",
    "download_file",
    "deduplicate_resources",
    "clean_filename",
    "sanitize_filename",
    "format_size",
    "VideoDownloadError",
    "ChromeConnectionError",
    "AwemeNotFoundError",
    "ResourceNotFoundError",
    "DownloadFailedError",
]