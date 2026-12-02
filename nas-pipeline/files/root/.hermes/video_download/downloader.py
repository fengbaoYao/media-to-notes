# video_download.downloader
"""Unified downloader for video resources."""
import asyncio
import logging
from pathlib import Path
from typing import List, Optional, Union

import httpx

from .models import VideoInfo, Resource, ResourceType, VideoQuality
from .exceptions import DownloadFailedError

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_DELAY = 2.0
CHUNK_SIZE = 65536
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.douyin.com/",
}


async def fetch_size(url: str) -> int:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.head(url, headers=DEFAULT_HEADERS)
            return int(response.headers.get("content-length", 0))
    except Exception:
        return 0


async def fetch_sizes(resources: List[Resource], max_concurrent: int = 10) -> List[Resource]:
    semaphore = asyncio.Semaphore(max_concurrent)

    async def fetch_one(res: Resource) -> Resource:
        if res.size_bytes > 0 or not res.urls:
            return res
        async with semaphore:
            size = await fetch_size(res.urls[0])
        res.size_bytes = size
        return res

    tasks = [fetch_one(r) for r in resources if r.size_bytes == 0 and r.urls]
    if tasks:
        await asyncio.gather(*tasks)
    return resources


async def download_file(
    url: str,
    output_path: str,
    referer: str = "https://www.douyin.com/",
    max_retries: int = MAX_RETRIES,
    retry_delay: float = RETRY_DELAY,
) -> bool:
    headers = {**DEFAULT_HEADERS, "Referer": referer}

    for attempt in range(1, max_retries + 1):
        try:
            total = 0
            downloaded = 0
            async with httpx.AsyncClient(follow_redirects=True, timeout=120.0) as client:
                async with client.stream("GET", url, headers=headers) as response:
                    if response.status_code != 200:
                        logger.warning("HTTP %d on attempt %d: %s", response.status_code, attempt, url[:80])
                        if attempt < max_retries:
                            await asyncio.sleep(retry_delay)
                            continue
                        return False
                    total = int(response.headers.get("content-length", 0))
                    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

                    loop = asyncio.get_event_loop()
                    with open(output_path, "wb") as f:
                        async for chunk in response.aiter_bytes(chunk_size=CHUNK_SIZE):
                            await loop.run_in_executor(None, f.write, chunk)
                            downloaded += len(chunk)
            return True
        except (httpx.TransportError, httpx.HTTPStatusError, OSError) as e:
            logger.warning("Download attempt %d/%d failed: %s", attempt, max_retries, e)
            if attempt < max_retries:
                await asyncio.sleep(retry_delay * attempt)
            else:
                logger.error("Download failed after %d retries: %s", max_retries, url[:80])
                return False
        except Exception as e:
            logger.error("Unexpected download error: %s", e)
            return False
    return False


class VideoDownloader:
    def __init__(self, video_info: VideoInfo):
        self.video_info = video_info

    async def fetch_all_sizes(self, max_concurrent: int = 10):
        self.video_info.resources = await fetch_sizes(
            self.video_info.resources, max_concurrent
        )

    def select_by_quality(self, quality: VideoQuality) -> Optional[Resource]:
        video_resources = [r for r in self.video_info.resources if r.is_video]
        if not video_resources:
            return None

        if quality == VideoQuality.ULTRA_4K:
            for r in video_resources:
                if r.field_path.startswith("bit_rate["):
                    return r
        elif quality == VideoQuality.HD_1080P:
            for r in video_resources:
                if r.field_path == "bit_rate[2]":
                    return r
                if r.width == 1920 and r.height == 1080:
                    return r
        elif quality == VideoQuality.ORIGINAL:
            return self.video_info.get_resource_by_field("play_addr")
        elif quality == VideoQuality.WATERMARK_FREE:
            return self.video_info.get_resource_by_field("download_addr")

        return video_resources[0] if video_resources else None

    async def download(
        self,
        output_dir: Union[str, Path],
        resource_filter: Optional[List[str]] = None,
        selected_fields: Optional[List[str]] = None,
        progress_callback=None,
    ) -> List[str]:
        output_dir = Path(output_dir).expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)

        downloaded = []

        for res in self.video_info.resources:
            if resource_filter and res.label not in resource_filter:
                continue
            if selected_fields and res.field_path not in selected_fields:
                continue

            if progress_callback:
                progress_callback(f"下载: {res.label}")

            if res.type == ResourceType.VIDEO:
                filename = self.video_info.base_filename(self._quality_extra(res)) + ".mp4"
                filepath = output_dir / filename
                ok = await download_file(res.urls[0], str(filepath))
                if ok:
                    downloaded.append(str(filepath))
            elif res.type == ResourceType.IMAGE:
                ext = self._guess_ext(res.urls[0])
                filename = self.video_info.base_filename(res.label.split("-")[1].strip()) + ext
                filepath = output_dir / filename
                ok = await download_file(res.urls[0], str(filepath))
                if ok:
                    downloaded.append(str(filepath))
            elif res.type == ResourceType.IMAGE_LIST:
                base = self.video_info.base_filename(res.label)
                for i, url in enumerate(res.urls):
                    ext = self._guess_ext(url)
                    filename = f"{base}_{i+1:02d}{ext}"
                    filepath = output_dir / filename
                    ok = await download_file(url, str(filepath))
                    if ok:
                        downloaded.append(str(filepath))
            elif res.type == ResourceType.AUDIO:
                filename = self.video_info.base_filename(res.label) + ".mp3"
                filepath = output_dir / filename
                ok = await download_file(res.urls[0], str(filepath))
                if ok:
                    downloaded.append(str(filepath))

        return downloaded

    def _quality_extra(self, res: Resource) -> str:
        if not res.is_video:
            return ""
        parts = res.label.split("-", 1)
        if len(parts) > 1:
            return parts[1].strip()
        return res.label

    def _guess_ext(self, url: str) -> str:
        if ".jpg" in url or ".jpeg" in url:
            return ".jpg"
        if ".png" in url:
            return ".png"
        if ".webp" in url:
            return ".webp"
        if ".gif" in url:
            return ".gif"
        return ".jpg"

    async def download_resource(self, resource: Resource, output_path: str) -> bool:
        if not resource.urls:
            return False
        return await download_file(resource.urls[0], output_path)