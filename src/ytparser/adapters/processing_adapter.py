"""Run track export through adapters without a Typer dependency."""

from collections.abc import Callable
from pathlib import Path

from ytparser.adapters.libraryadapter import export_library
from ytparser.core.processing import ProcessingParams, ProcessingResult

Exporter = Callable[[Path, object, str, Path, object], list[Path]]


def process_tracks(
    source: Path,
    output: Path,
    params: ProcessingParams,
    exporter: Exporter | None = None,
) -> ProcessingResult:
    """Cut, tag and publish tracks using the existing library adapter."""
    run_export = exporter or export_library
    created = run_export(
        source,
        params.tracklist,
        params.album,
        output,
        params.profile,
    )
    return ProcessingResult(paths=tuple(created))
