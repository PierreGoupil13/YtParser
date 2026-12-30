"""Exécuter un travail audio hors du serveur, sans accès à sa persistance."""

import logging
import multiprocessing
import os
import signal
import tempfile
from collections.abc import Callable
from contextlib import ExitStack
from multiprocessing.connection import Connection
from pathlib import Path
from threading import Event

logger = logging.getLogger(__name__)


class AudioWorkError(RuntimeError):
    """Le sous-processus audio n'a pas produit de résultat."""


class AudioWorkCancelled(Exception):
    """Le travail audio a été interrompu à la demande du serveur."""


def _execute(connection: Connection, run: Callable[[], object], temp_dir: str) -> None:
    with connection:
        if os.name != "nt":
            os.setsid()
        connection.send(True)
        if not connection.recv():
            return
        if os.name != "nt":
            from threading import Thread

            def stop_when_parent_exits() -> None:
                try:
                    connection.recv()
                except EOFError:
                    os.killpg(os.getpgrp(), signal.SIGKILL)

            Thread(target=stop_when_parent_exits, daemon=True).start()
        tempfile.tempdir = temp_dir
        os.environ.update(TMP=temp_dir, TEMP=temp_dir, TMPDIR=temp_dir)
        try:
            result = run()
        except Exception:
            logger.exception("Le travail audio a échoué.")
            connection.send((False, None))
        else:
            connection.send((True, result))


def run_audio_work[T](run: Callable[[], T], cancelled: Event, temp_root: Path | None = None) -> T:
    """Isoler le travail audio et borner son arrêt à son propre groupe."""
    if cancelled.is_set():
        raise AudioWorkCancelled
    with tempfile.TemporaryDirectory(prefix="ytparser-audio-", dir=temp_root) as temp:
        return _run_worker(run, cancelled, temp)


def _run_worker[T](run: Callable[[], T], cancelled: Event, temp_dir: str) -> T:
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    worker = context.Process(target=_execute, args=(child, run, temp_dir))
    with parent, child:
        worker.start()
        child.close()
        try:
            with ExitStack() as stack:
                pid = worker.pid
                if pid is None:
                    raise AudioWorkError("Le travail audio n'a pas démarré.")
                if os.name == "nt":
                    from ytparser.adapters.windows_job import WindowsJob

                    job = stack.enter_context(WindowsJob(pid))
                    stop = job.terminate
                else:

                    def stop() -> None:
                        try:
                            os.killpg(pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass

                while not parent.poll(0.05):
                    if cancelled.is_set():
                        worker.kill()
                        raise AudioWorkCancelled
                if not parent.recv():
                    raise AudioWorkError("Le travail audio n'a pas démarré.")
                try:
                    parent.send(not cancelled.is_set())
                    while not cancelled.is_set():
                        if parent.poll(0.05):
                            succeeded, result = parent.recv()
                            if not succeeded:
                                raise AudioWorkError("Le travail audio a échoué.")
                            if cancelled.is_set():
                                raise AudioWorkCancelled
                            worker.join(timeout=5)
                            if worker.is_alive() or worker.exitcode != 0:
                                raise AudioWorkError("Le travail audio ne s'est pas arrêté.")
                            return result
                    raise AudioWorkCancelled
                except BaseException:
                    stop()
                    raise
        except (EOFError, BrokenPipeError) as error:
            raise AudioWorkError("Le sous-processus audio s'est arrêté sans résultat.") from error
        finally:
            if worker.is_alive():
                worker.join(timeout=5)
            if worker.is_alive():
                worker.kill()
            worker.join()
            worker.close()
