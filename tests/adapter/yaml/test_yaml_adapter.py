from ytparser.adapters.yamladapter import load_tracklist, save_tracklist
from ytparser.core.models import Track, Tracklist


def test_tracklist_file_round_trip(tmp_path) -> None:
    original = Tracklist(
        tracks=(
            Track(1, 0, 65.123, "Été", "Artiste A"),
            Track(2, 65.123, 3723.486, "Final", "Artiste B"),
        )
    )
    path = tmp_path / "tracklist.yaml"

    save_tracklist(path, original)

    assert path.is_file()
    assert load_tracklist(path) == original


def test_comments_are_written_after_the_start_time_and_ignored_on_reading(tmp_path) -> None:
    original = Tracklist((Track(1, 0, 65.5, "A", "X"), Track(2, 65.5, 120, "B", "X")))
    path = tmp_path / "tracklist.yaml"

    save_tracklist(path, original, {2: "to check by ear: test"})

    lines = path.read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if "#" in line] == [
        "  start: '00:01:05.5'  # to check by ear: test"
    ]
    assert load_tracklist(path) == original
