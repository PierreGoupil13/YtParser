"""Prepare plans without depending on the Typer CLI."""

import tempfile
from pathlib import Path

from ytparser.adapters.signaladapter import load_signal
from ytparser.adapters.ytdlpadapter import (
    download_audio,
    fetch_video_info,
)
from ytparser.core.download import OutputFormat
from ytparser.core.loudness import rms_dbfs
from ytparser.core.plan import build_tracklist, build_tracklist_from_cut_points
from ytparser.core.planning import PreparedPlan
from ytparser.core.refine import DEFAULT_RADIUS, refine_tracklist
from ytparser.core.silence import cut_points, detect_silences
from ytparser.core.sources import NoTimestampsError, select_source
from ytparser.core.spectralchange import find_candidates, spectral_change
from ytparser.core.spectrum import stft


def prepare_plan(
    url: str,
    artist: str | None = None,
    refine: bool = False,
    refine_position: float = 1.0,
    refine_radius: float = DEFAULT_RADIUS,
    refine_spectral: bool = False,
    comment_choice: int | None = None,
) -> PreparedPlan:
    """Fetch, select, optionally fall back and optionally refine a plan."""
    info = fetch_video_info(url)
    warnings: list[str] = []

    try:
        selection = select_source(info, comment_choice)
    except NoTimestampsError:
        source = "silence"
        with tempfile.TemporaryDirectory(prefix="ytparser-silence-") as temp:
            audio = download_audio(url, OutputFormat.M4A, Path(temp))
            signal = load_signal(audio)
        silences = detect_silences(rms_dbfs(signal))
        tracklist = build_tracklist_from_cut_points(
            cut_points(silences),
            signal.duration,
            artist,
        )
        warnings.append("Repli par silence approximatif : vérifier les pistes à l'écoute.")
    else:
        source = selection.source
        tracklist = build_tracklist(selection.entries, info.duration, artist)

    original = tracklist
    refinements = ()
    if refine and source != "silence":
        with tempfile.TemporaryDirectory(prefix="ytparser-refine-") as temp:
            audio = download_audio(url, OutputFormat.M4A, Path(temp))
            signal = load_signal(audio)
        candidates = (
            find_candidates(spectral_change(stft(signal, hop=512))) if refine_spectral else []
        )
        tracklist, refinement_list = refine_tracklist(
            tracklist,
            rms_dbfs(signal),
            candidates,
            radius=refine_radius,
            position=refine_position,
        )
        refinements = tuple(refinement_list)
    elif refine and source == "silence":
        warnings.append("Affinage demandé mais non appliqué au repli par silence.")

    return PreparedPlan(
        title=info.title,
        duration=info.duration,
        source=source,
        tracklist=tracklist,
        original_tracklist=original,
        refinements=refinements,
        warnings=tuple(warnings),
    )
