"""
Convenience bridge re-exporting MediaResilienceCascade from core.media_resilience_cascade.
"""
from core.media_resilience_cascade import (
    MediaResilienceCascade,
    CascadeTier,
    FallbackResult,
    YtDlpHardenedRunner,
    PexelsClient,
    PixabayClient,
    NASAClient,
    NASAOpenMediaClient,
    NASAImageFetcher,
    DvidsClient,
    WikimediaClient,
    WikimediaCommonsClient,
)

VideoFetchCoordinator = MediaResilienceCascade

__all__ = [
    "MediaResilienceCascade",
    "VideoFetchCoordinator",
    "CascadeTier",
    "FallbackResult",
    "YtDlpHardenedRunner",
    "PexelsClient",
    "PixabayClient",
    "NASAClient",
    "NASAOpenMediaClient",
    "NASAImageFetcher",
    "DvidsClient",
    "WikimediaClient",
    "WikimediaCommonsClient",
]
