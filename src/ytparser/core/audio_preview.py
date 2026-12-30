"""Pure values describing a private temporary audio preview."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AudioPreview:
    path: Path
    expires_at: datetime
