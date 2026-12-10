"""Exception hierarchy for video_downloader."""


class VideoDownloaderError(Exception):
    """Base exception for all video downloader errors."""


class PlaylistError(VideoDownloaderError):
    """Raised when a playlist cannot be parsed or is malformed."""


class DownloadError(VideoDownloaderError):
    """Raised when a download fails."""


class QualityNotFoundError(VideoDownloaderError):
    """Raised when the requested quality is not available."""


class ExpiryError(VideoDownloaderError):
    """Raised when a signed URL or playlist has expired."""


class TokenExpiredError(ExpiryError, DownloadError):
    """Raised when a download link or token expires (e.g. HTTP 410 Gone)."""

    def __init__(
        self,
        message: str = "Срок действия ссылки истек (HTTP 410 Gone)",
        percent: float | None = None,
    ):
        super().__init__(message)
        self.percent = percent



class DownloadCancelledError(VideoDownloaderError):
    """Raised when a download is cancelled by the user."""

