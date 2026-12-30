from pathlib import Path

from ytparser.adapters import planning_adapter
from ytparser.core.models import Track, Tracklist
from ytparser.core.planning import PreparedPlan, preserve_corrections
from ytparser.core.refine import Refinement
from ytparser.core.video import Chapter, VideoInfo


def test_prepare_plan_uses_chapters_without_cli(monkeypatch, tmp_path: Path) -> None:
    info = VideoInfo(
        title="Compilation",
        duration=90.0,
        description="",
        chapters=(
            Chapter(0.0, "A - First"),
            Chapter(45.0, "B - Second"),
        ),
        comments=(),
    )
    monkeypatch.setattr(planning_adapter, "fetch_video_info", lambda _url: info)

    result = planning_adapter.prepare_plan(
        "https://www.youtube.com/watch?v=example",
        artist="Test",
    )

    assert result.title == "Compilation"
    assert result.source == "chapters"
    assert [track.title for track in result.tracklist.tracks] == ["First", "Second"]
    assert result.warnings == ()


def test_correction_preserves_source_origin_and_refinements() -> None:
    tracklist = Tracklist(
        (
            Track(number=1, start=0.0, end=45.123, title="One", artist="A"),
            Track(number=2, start=45.123, end=90.0, title="Two", artist="B"),
        )
    )
    corrected = Tracklist(
        (
            Track(number=1, start=0.0, end=46.0, title="One changed", artist="A"),
            Track(number=2, start=46.0, end=90.0, title="Two", artist="B"),
        )
    )
    prepared = PreparedPlan(
        title="Compilation",
        duration=90.0,
        source="chapters",
        tracklist=tracklist,
        original_tracklist=tracklist,
        refinements=(Refinement(track=2, original=45.0, refined=45.123, method="silence"),),
        warnings=("À vérifier",),
    )

    result = preserve_corrections(prepared, corrected)

    assert result.tracklist == corrected
    assert result.source == "chapters"
    assert result.original_tracklist == tracklist
    assert result.warnings == ("À vérifier",)
    boundaries = result.as_boundaries()
    assert boundaries[0].original == 45.0
    assert boundaries[0].proposed == 45.123
    assert boundaries[0].method == "silence"
