"""
Media Candidate Data Model
==========================
Unified dataclass representing media retrieved from Tier 1 (Pexels, Pixabay),
Tier 2 (Wikimedia, NASA, DVIDS), or Tier 3 procedural engines.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, Optional


@dataclass
class MediaCandidate:
    id: str
    source: str               # "pexels", "pixabay", "nasa", "dvids", "wikimedia", "procedural"
    media_type: str           # "video" or "image"
    url: str                  # Stream URL, CDN link, or file path representation
    width: int                # Native or target width
    height: int               # Native or target height
    duration: float           # Duration in seconds (0.0 for static images)
    title: str = ""           # Asset title or description
    tags: str = ""            # Comma-separated keyword tags
    license: str = "free"     # "public_domain", "pixabay", "pexels", "cc-by", etc.
    author: str = ""          # Creator, attribution, or agency name
    metadata: Dict[str, Any] = field(default_factory=dict)
    local_path: Optional[Path] = None  # Populated once downloaded or generated locally

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "media_type": self.media_type,
            "url": self.url,
            "width": self.width,
            "height": self.height,
            "duration": self.duration,
            "title": self.title,
            "tags": self.tags,
            "license": self.license,
            "author": self.author,
            "metadata": self.metadata,
            "local_path": str(self.local_path) if self.local_path else None,
        }
