# video_download.models
"""Data models for video download."""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class ResourceType(Enum):
    VIDEO = "video"
    IMAGE = "image"
    IMAGE_LIST = "image_list"
    AUDIO = "audio"


class VideoQuality(Enum):
    ULTRA_4K = "4k"
    HD_1080P = "1080p"
    HD_720P = "720p"
    SD_540P = "540p"
    ORIGINAL = "original"
    WATERMARK_FREE = "wf"


@dataclass
class Resource:
    """A downloadable resource (video, image, etc.)."""
    type: ResourceType
    label: str
    urls: List[str]
    width: int = 0
    height: int = 0
    size_bytes: int = 0
    field_path: str = ""  # e.g. "bit_rate[0]", "origin_cover"

    @property
    def size_mb(self) -> float:
        if self.size_bytes <= 0:
            return 0.0
        return self.size_bytes / 1024 / 1024

    @property
    def is_video(self) -> bool:
        return self.type == ResourceType.VIDEO

    @property
    def quality_label(self) -> str:
        if not self.is_video:
            return self.label
        return f"{self.label} ({self.width}x{self.height})"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "label": self.label,
            "urls": self.urls,
            "width": self.width,
            "height": self.height,
            "size_mb": round(self.size_mb, 1),
            "field_path": self.field_path,
        }


@dataclass
class VideoInfo:
    """All information about a video."""
    aweme_id: str
    title: str
    author: str
    create_time: datetime
    duration_ms: int
    width: int
    height: int
    resources: List[Resource] = field(default_factory=list)

    @property
    def duration_str(self) -> str:
        s = self.duration_ms // 1000
        m, sec = divmod(s, 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h}:{m:02d}:{sec:02d}"
        return f"{m}:{sec:02d}"

    @property
    def date_str(self) -> str:
        return self.create_time.strftime("%Y-%m-%d")

    def base_filename(self, extra: str = "") -> str:
        """Generate base filename from video metadata."""
        author_clean = _clean_filename(self.author)
        title_clean = _clean_filename(self.title[:50])
        date_str = self.date_str
        if extra:
            return f"{date_str}_{author_clean}_{title_clean}_{extra}"
        return f"{date_str}_{author_clean}_{title_clean}"

    def get_resources_by_type(self, res_type: ResourceType) -> List[Resource]:
        return [r for r in self.resources if r.type == res_type]

    def get_resource_by_field(self, field_path: str) -> Optional[Resource]:
        for r in self.resources:
            if r.field_path == field_path:
                return r
        return None

    def to_dict(self) -> dict:
        return {
            "aweme_id": self.aweme_id,
            "title": self.title,
            "author": self.author,
            "create_time": self.create_time.isoformat(),
            "duration": self.duration_str,
            "resources": [r.to_dict() for r in self.resources],
        }


def _clean_filename(name: str) -> str:
    """Remove characters that can't be used in filenames."""
    if not name:
        return "untitled"
    name = name[:80].strip()
    # ASCII quotes
    for char in ['/', '\\', '*', '?', '"', '<', '>', '|', ':']:
        name = name.replace(char, '-')
    # Chinese/curly quotes (U+201x, U+300x)
    name = name.replace('\u201c', '-')  # "
    name = name.replace('\u201d', '-')  # "
    name = name.replace('\u300c', '-')  # "
    name = name.replace('\u300d', '-')  # "
    name = name.replace('\u2018', '-')  # '
    name = name.replace('\u2019', '-')  # '
    return name
