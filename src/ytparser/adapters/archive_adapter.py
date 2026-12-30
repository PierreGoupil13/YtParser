"""Gérer l'expiration persistante des archives privées."""

import json
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock

from ytparser.adapters.persistence import Operation, Persistence

logger = logging.getLogger(__name__)


class ArchiveService:
    def __init__(
        self,
        persistence: Persistence,
        root: Path | None,
        ttl_days: int,
        clock: Callable[[], datetime],
    ) -> None:
        self.persistence = persistence
        self.root = root.resolve() if root is not None else None
        self.ttl = timedelta(days=ttl_days)
        self.clock = clock
        self.lock = Lock()

    def path(self, treatment_id: str) -> Path | None:
        if self.root is None:
            return None
        path = self.root / "archives" / f"{treatment_id}.zip"
        if path.resolve() != path:
            raise OSError("Le chemin de l'archive contient un lien.")
        return path

    def inspect(self, operation: Operation) -> tuple[dict, dict, Path | None]:
        with self.lock:
            current = self.persistence.get_operation(operation.id)
            if current is None or current.treatment_link is None:
                raise LookupError("Traitement introuvable.")
            treatment_id = current.treatment_link.treatment_id
            result = json.loads(current.result_json)
            expiry = datetime.fromisoformat(result["archive_creee_le"]) + self.ttl
            recorded_expiry = result.get("archive_expire_le")
            if recorded_expiry is not None or self.clock() >= expiry:
                if recorded_expiry is None:
                    recorded_expiry = expiry.isoformat()
                    result["archive_expire_le"] = recorded_expiry
                    self.persistence.update_operation(
                        operation.id, status="terminee", result=result
                    )
                try:
                    path = self.path(treatment_id)
                    if path is not None:
                        path.unlink(missing_ok=True)
                except OSError:
                    logger.exception("Le nettoyage de l'archive %s a échoué.", treatment_id)
                    cleanup = "echec"
                else:
                    cleanup = "termine"
                if result.get("archive_nettoyage") != cleanup:
                    result["archive_nettoyage"] = cleanup
                    self.persistence.update_operation(
                        operation.id, status="terminee", result=result
                    )
                return (
                    result,
                    {
                        "statut": "expire",
                        "expire_le": recorded_expiry,
                        "nettoyage": cleanup,
                    },
                    None,
                )
            try:
                path = self.path(treatment_id)
            except OSError:
                logger.exception("L'archive %s n'est pas accessible.", treatment_id)
                path = None
            if path is not None and not path.is_file():
                path = None
            return (
                result,
                {
                    "statut": "disponible" if path is not None else "indisponible",
                    "expire_le": expiry.isoformat(),
                },
                path,
            )

    def sweep(self) -> None:
        for operation in self.persistence.treatment_results():
            try:
                self.inspect(operation)
            except LookupError:
                # Une suppression administrative a pu retirer ce résultat entre les deux lectures.
                continue

    def remove(self, treatment_id: str) -> None:
        with self.lock:
            path = self.path(treatment_id)
            if path is not None:
                path.unlink(missing_ok=True)
