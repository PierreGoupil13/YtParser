"""Pure parameters and result for shared audio processing."""

from dataclasses import dataclass
from pathlib import Path

from ytparser.core.models import Tracklist
from ytparser.core.profiles import OutputProfile


@dataclass(frozen=True, slots=True)
class ProcessingParams:
    tracklist: Tracklist
    album: str
    profile: OutputProfile


@dataclass(frozen=True, slots=True)
class ProcessingResult:
    paths: tuple[Path, ...]
