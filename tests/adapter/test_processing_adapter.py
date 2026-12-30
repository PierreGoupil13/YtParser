from pathlib import Path

from ytparser.adapters.processing_adapter import process_tracks
from ytparser.core.models import Track, Tracklist
from ytparser.core.processing import ProcessingParams
from ytparser.core.profiles import DEFAULT_PROFILE


def test_processing_params_use_existing_export_adapter(tmp_path: Path) -> None:
    source = tmp_path / "source.m4a"
    output = tmp_path / "library"
    source.touch()
    tracklist = Tracklist((Track(number=1, start=0.0, end=5.0, title="One", artist="A"),))
    params = ProcessingParams(
        tracklist=tracklist,
        album="Compilation",
        profile=DEFAULT_PROFILE,
    )
    received: list[object] = []

    def fake_export(source_arg, tracklist_arg, album_arg, output_arg, profile_arg):
        received.extend((source_arg, tracklist_arg, album_arg, output_arg, profile_arg))
        return [output_arg / "01 - One.m4a"]

    result = process_tracks(source, output, params, exporter=fake_export)

    assert result.paths == (output / "01 - One.m4a",)
    assert received == [source, tracklist, "Compilation", output, DEFAULT_PROFILE]
