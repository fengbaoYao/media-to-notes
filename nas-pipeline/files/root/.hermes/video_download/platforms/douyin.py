# video_download.platforms.douyin
"""Douyin (TikTok) video downloader implementation."""
import asyncio
import json
from datetime import datetime
from typing import Dict, List, Optional, Any

from ..models import VideoInfo, Resource, ResourceType
from ..playwright_manager import PlaywrightManager
from ..exceptions import AwemeNotFoundError


def _decode_addr(addr: str) -> str:
    if not addr:
        return ""
    return (addr
            .replace("\\u002F", "/")
            .replace("\\u003A", ":")
            .replace("\\u0026", "&")
            .replace("\\u0025", "%"))


def _get_nested(data: Any, *keys) -> Any:
    for k in keys:
        if isinstance(data, dict):
            data = data.get(k)
        else:
            return None
    return data


def width_of(obj: Dict) -> int:
    return obj.get("width", 0) if isinstance(obj, dict) else 0


def height_of(obj: Dict) -> int:
    return obj.get("height", 0) if isinstance(obj, dict) else 0


class DouYinDownloader:
    """Downloads videos from Douyin using Playwright.

    Automatically selects CDP or headless mode based on PlaywrightManager config.
    Set CHROME_CDP_URL env to use CDP; otherwise uses headless + storage_state.
    """

    def __init__(
        self,
        cdp_url: Optional[str] = None,
        state_file: Optional[str] = None,
        headless: bool = False,
    ):
        self._manager = PlaywrightManager(
            cdp_url=cdp_url,
            state_file=state_file,
            headless=headless,
        )

    async def __aenter__(self):
        await self._manager.connect()
        return self

    async def __aexit__(self, *args):
        await self._manager.disconnect()

    async def get_video_info(self, share_url: str) -> VideoInfo:
        if not self._manager._browser:
            raise RuntimeError("Use 'async with' context manager")

        page = await self._manager.new_page()
        response_text: Optional[str] = None

        async def handle_response(response):
            nonlocal response_text
            if "aweme/detail" in response.url and "aweme_id" in response.url:
                try:
                    response_text = await response.text()
                except Exception:
                    pass

        page.on("response", handle_response)

        await page.goto(share_url, wait_until="domcontentloaded", timeout=60000)

        for _ in range(20):
            await asyncio.sleep(0.5)
            if response_text:
                break

        await page.close()

        if not response_text:
            raise AwemeNotFoundError(
                f"Could not capture aweme/detail API for: {share_url}"
            )

        return self._parse_response(response_text)

    def _parse_response(self, response_text: str) -> VideoInfo:
        data = json.loads(response_text)
        aweme = data.get("aweme_detail", {})
        video = aweme.get("video", {})

        aweme_id = str(aweme.get("aweme_id", ""))
        title = aweme.get("desc", "")
        author = _get_nested(aweme, "author", "nickname") or "unknown"
        duration_ms = video.get("duration", 0)
        width = video.get("width", 0)
        height = video.get("height", 0)

        create_time = datetime.now()
        ts = aweme.get("create_time", 0)
        if ts:
            create_time = datetime.fromtimestamp(ts)

        resources = self._extract_resources(aweme, video)

        return VideoInfo(
            aweme_id=aweme_id,
            title=title,
            author=author,
            create_time=create_time,
            duration_ms=duration_ms,
            width=width,
            height=height,
            resources=resources,
        )

    def _extract_resources(self, aweme: Dict, video: Dict) -> List[Resource]:
        resources: List[Resource] = []

        bit_rates = video.get("bit_rate", [])
        for i, br in enumerate(bit_rates):
            urls = _get_nested(br, "play_addr", "url_list") or []
            if not urls:
                continue
            w = _get_nested(br, "play_addr", "width") or 0
            h = _get_nested(br, "play_addr", "height") or 0
            gear = _get_nested(br, "gear_name") or "unknown"
            resources.append(Resource(
                type=ResourceType.VIDEO,
                label=f"视频-{gear}",
                urls=[_decode_addr(u) for u in urls],
                width=w,
                height=h,
                field_path=f"bit_rate[{i}]",
            ))

        play_addr_urls = _get_nested(video, "play_addr", "url_list") or []
        if play_addr_urls:
            resources.append(Resource(
                type=ResourceType.VIDEO,
                label="视频-play_addr",
                urls=[_decode_addr(u) for u in play_addr_urls],
                width=width_of(video.get("play_addr", {})),
                height=height_of(video.get("play_addr", {})),
                field_path="play_addr",
            ))

        download_addr_urls = _get_nested(video, "download_addr", "url_list") or []
        if download_addr_urls:
            resources.append(Resource(
                type=ResourceType.VIDEO,
                label="视频-download_addr",
                urls=[_decode_addr(u) for u in download_addr_urls],
                width=width_of(video.get("download_addr", {})),
                height=height_of(video.get("download_addr", {})),
                field_path="download_addr",
            ))

        origin_cover_urls = _get_nested(video, "origin_cover", "url_list") or []
        if origin_cover_urls:
            resources.append(Resource(
                type=ResourceType.IMAGE,
                label="封面-原始封面",
                urls=origin_cover_urls,
                field_path="origin_cover",
            ))

        dynamic_cover_urls = _get_nested(video, "dynamic_cover", "url_list") or []
        if dynamic_cover_urls:
            resources.append(Resource(
                type=ResourceType.IMAGE,
                label="封面-动态封面",
                urls=dynamic_cover_urls,
                field_path="dynamic_cover",
            ))

        cover_urls = _get_nested(video, "cover", "url_list") or []
        if cover_urls:
            resources.append(Resource(
                type=ResourceType.IMAGE,
                label="封面-video.cover",
                urls=cover_urls,
                field_path="cover",
            ))

        chapter_list = aweme.get("chapter_list", [])
        if chapter_list:
            chapter_urls = [ch.get("url", "") for ch in chapter_list if ch.get("url")]
            if chapter_urls:
                resources.append(Resource(
                    type=ResourceType.IMAGE_LIST,
                    label=f"章节图-共{len(chapter_urls)}张",
                    urls=chapter_urls,
                    field_path="chapter_list",
                ))

        images = aweme.get("images", [])
        if images:
            image_urls = []
            for img in images:
                urls = _get_nested(img, "url_list") or []
                if urls:
                    image_urls.append(urls[0])
            if image_urls:
                resources.append(Resource(
                    type=ResourceType.IMAGE_LIST,
                    label=f"图集-共{len(image_urls)}张",
                    urls=image_urls,
                    field_path="images",
                ))

        music_play_url = _get_nested(aweme, "music", "play_url", "url_list")
        if music_play_url:
            resources.append(Resource(
                type=ResourceType.AUDIO,
                label="原声音乐",
                urls=music_play_url,
                field_path="music.play_url",
            ))

        return resources