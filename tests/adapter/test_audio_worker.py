import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Event
from time import monotonic, sleep

import pytest

from ytparser.adapters.audio_worker import AudioWorkCancelled, run_audio_work


def _start_child(ready: Path, release: Path, output: Path) -> None:
    program = """\
from pathlib import Path
from sys import argv
from time import monotonic, sleep

ready, release, output = map(Path, argv[1:])
ready.touch()
deadline = monotonic() + 10
while monotonic() < deadline and not release.exists():
    sleep(0.01)
output.touch()
"""
    subprocess.run(
        [sys.executable, "-c", program, str(ready), str(release), str(output)], check=True
    )


def test_audio_work_can_be_cancelled_with_its_child(tmp_path: Path) -> None:
    ready = tmp_path / "ready"
    release = tmp_path / "release"
    output = tmp_path / "output"
    cancelled = Event()
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            run_audio_work, partial(_start_child, ready, release, output), cancelled
        )
        try:
            deadline = monotonic() + 5
            while not ready.exists() and not future.done() and monotonic() < deadline:
                sleep(0.01)
            if future.done():
                future.result()
            assert ready.is_file()
        finally:
            cancelled.set()
        with pytest.raises(AudioWorkCancelled):
            future.result(timeout=5)
    release.touch()
    sleep(0.1)
    assert not output.exists()
