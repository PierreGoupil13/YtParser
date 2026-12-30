"""Synchroniser une annulation avec les mises à jour d'un travail local."""

from collections.abc import Callable
from threading import Event, Lock

from ytparser.adapters.audio_worker import AudioWorkCancelled


class OperationControl:
    def __init__(self) -> None:
        self.cancelled = Event()
        self.lock = Lock()

    def checkpoint(self) -> None:
        if self.cancelled.is_set():
            raise AudioWorkCancelled

    def commit[T](self, action: Callable[[], T]) -> T:
        with self.lock:
            self.checkpoint()
            return action()
