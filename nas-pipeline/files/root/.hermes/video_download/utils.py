# video_download.utils
"""Shared utility functions."""
import re
from typing import List

from .models import Resource, ResourceType


def deduplicate_resources(resources: List[Resource]) -> List[Resource]:
    """Keep only the highest-bitrate resource per unique resolution."""
    seen = {}
    for r in resources:
        if r.type != ResourceType.VIDEO:
            seen.setdefault(id(r), r)
            continue
        key = (r.width, r.height)
        if key not in seen or r.size_bytes > seen[key].size_bytes:
            seen[key] = r
    return list(seen.values())


def clean_filename(name: str, max_length: int = 80) -> str:
    """Remove characters that can't be used in filenames."""
    if not name:
        return "untitled"
    name = name[:max_length].strip()
    for char in ['/', '\\', '*', '?', '"', '<', '>', '|', ':']:
        name = name.replace(char, '-')
    for char in ['\u201c', '\u201d', '\u300c', '\u300d', '\u2018', '\u2019']:
        name = name.replace(char, '-')
    return name


def sanitize_filename(name: str, max_length: int = 80) -> str:
    """Produce a safe ASCII-ish filename (for NAS / Docker compatibility)."""
    if not name:
        return "untitled"
    name = name[:max_length].strip()
    name = re.sub(r'[\\/:*?"<>|]', '-', name)
    name = re.sub(r'\s+', ' ', name)
    return name.strip()


def format_size(size_bytes: int) -> str:
    """Human-readable file size."""
    if size_bytes <= 0:
        return "未知大小"
    mb = size_bytes / 1024 / 1024
    if mb >= 1024:
        return f"{mb/1024:.1f} GB"
    return f"{mb:.1f} MB"