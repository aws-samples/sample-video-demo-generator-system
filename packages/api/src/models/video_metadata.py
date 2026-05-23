"""Video metadata models."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class VideoQuality(StrEnum):
    """Video quality options."""

    HD_720 = "720p"
    FHD_1080 = "1080p"
    UHD_4K = "4k"


class NarrationStatus(StrEnum):
    """Narration processing status."""

    REALTIME = "REALTIME"
    DEFERRED = "DEFERRED"
    MERGED = "MERGED"
    NONE = "NONE"


class VideoMetadata(BaseModel):
    """Metadata for a generated demo video."""

    demo_id: str
    user_id: str
    s3_bucket: str
    s3_key: str
    cloudfront_url: str | None = None
    duration_seconds: float = 0.0
    file_size_bytes: int = 0
    resolution: VideoQuality = VideoQuality.FHD_1080
    fps: int = Field(default=30, ge=1, le=60)
    narration_status: NarrationStatus = NarrationStatus.NONE
    created_at: datetime | None = None
    retention_days: int = Field(default=90, ge=1, le=365)
