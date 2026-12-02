# video_download.exceptions
"""Custom exceptions for video download module."""


class VideoDownloadError(Exception):
    """Base exception for video download."""
    pass


class ChromeConnectionError(VideoDownloadError):
    """Failed to connect to Chrome via CDP."""
    pass


class AwemeNotFoundError(VideoDownloadError):
    """Could not capture aweme/detail API response."""
    pass


class ResourceNotFoundError(VideoDownloadError):
    """Requested resource type not found in response."""
    pass


class DownloadFailedError(VideoDownloadError):
    """File download failed."""
    pass
