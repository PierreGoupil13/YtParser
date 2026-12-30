"""Préparer puis publier un traitement à partir de sa copie figée."""

import json
import logging
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from ytparser.adapters.audio_worker import AudioWorkCancelled, run_audio_work
from ytparser.adapters.operation_control import OperationControl
from ytparser.adapters.persistence import Operation, Persistence, Treatment
from ytparser.adapters.processing_adapter import process_tracks
from ytparser.adapters.ytdlpadapter import download_audio
from ytparser.core.download import OutputFormat
from ytparser.core.models import Track, Tracklist
from ytparser.core.processing import ProcessingParams
from ytparser.core.profiles import get_profile

logger = logging.getLogger(__name__)


def prepare_treatment(url: str, params: ProcessingParams, work: Path) -> tuple[Path, ...]:
    source_dir = work / "source"
    source_dir.mkdir()
    source = download_audio(url, params.profile.format, source_dir)
    return process_tracks(source, work / "pistes", params).paths


def _write_archive(path: Path, files: tuple[Path, ...]) -> None:
    with ZipFile(path, mode="x", compression=ZIP_STORED) as archive:
        for file in files:
            archive.write(file, file.name)


def _inside(path: Path, root: Path) -> bool:
    return path.is_relative_to(root) and path != root and path.resolve() == path


class TreatmentService:
    def __init__(
        self,
        persistence: Persistence,
        library_root: Path | None,
        archive_root: Path | None,
        preparer: Callable[[str, ProcessingParams, Path], tuple[Path, ...]] | None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.persistence = persistence
        self.library_root = library_root.resolve() if library_root is not None else None
        self.archive_root = archive_root.resolve() if archive_root is not None else None
        self.preparer = preparer
        self.clock = clock

    def execute(self, treatment: Treatment, operation_id: str, control: OperationControl) -> None:
        update = partial(self.persistence.update_operation, operation_id)
        if self.library_root is None or self.archive_root is None:
            control.commit(
                partial(
                    update,
                    status="echouee",
                    error={
                        "code": "TRAITEMENT_NON_CONFIGURE",
                        "message": "LIBRARY_ROOT et ARCHIVE_ROOT sont requis.",
                    },
                )
            )
            return
        account = self.persistence.get_account(treatment.owner_id)
        if account is None:
            control.commit(
                partial(
                    update,
                    status="echouee",
                    error={"code": "COMPTE_INTROUVABLE", "message": "Compte introuvable."},
                )
            )
            return

        data = json.loads(treatment.frozen_json)
        params = ProcessingParams(
            Tracklist(tuple(Track(**track) for track in data["tracklist"]["tracks"])),
            data["album"],
            get_profile(OutputFormat(data["format"])),
        )
        work = self.archive_root / "traitements" / treatment.id
        personal = self.library_root / account.identifier
        archive = self.archive_root / "archives" / f"{treatment.id}.zip"
        staging = personal / f".{treatment.id}"

        try:
            control.commit(partial(update, status="en_cours", step="preparation_pistes"))
            if not _inside(work, self.archive_root):
                raise OSError("Le dossier du traitement contient un lien.")
            work.mkdir(parents=True)
            if self.preparer is None:
                run = partial(prepare_treatment, data["url"], params, work)
                files = run_audio_work(run, control.cancelled, work)
            else:
                files = self.preparer(data["url"], params, work)
            control.checkpoint()
            if len(files) != len(params.tracklist.tracks):
                raise ValueError("Le traitement n'a pas produit une sortie par piste.")
            relative_paths = tuple(file.relative_to(work / "pistes") for file in files)
            if any(".." in path.parts for path in relative_paths):
                raise ValueError("Un chemin de piste ne correspond pas à sa zone de préparation.")
            targets = tuple(personal / path for path in relative_paths)
            if len(set(targets)) != len(targets) or any(
                target.exists() or target.is_symlink() for target in targets
            ):
                raise FileExistsError("Une piste de destination existe déjà.")
            if any(target.parent.resolve() != target.parent for target in targets):
                raise OSError("Le dossier de destination contient un lien.")

            control.commit(partial(update, status="en_cours", step="creation_archive"))
            temporary_zip = work / "resultat.zip"
            _write_archive(temporary_zip, files)
            archive_created_at = self.clock()
            if not _inside(archive.parent, self.archive_root):
                raise OSError("Le dossier des archives contient un lien.")
            archive.parent.mkdir(parents=True, exist_ok=True)
            self._publish(operation_id, "archive", archive, temporary_zip)

            control.commit(partial(update, status="en_cours", step="publication"))
            staging.mkdir(parents=True)
            for index, (file, target) in enumerate(zip(files, targets, strict=True)):
                control.checkpoint()
                if target.parent.resolve() != target.parent:
                    raise OSError("Le dossier de destination contient un lien.")
                target.parent.mkdir(parents=True, exist_ok=True)
                # Le lien final est créé sur le volume de sa destination, sans écrasement.
                staged = staging / str(index)
                shutil.copyfile(file, staged)
                self._publish(operation_id, "bibliotheque", target, staged)
            tracks = [
                {
                    "numero": track.number,
                    "nom": file.name,
                    "titre": track.title,
                    "artiste": track.artist,
                    "taille_octets": file.stat().st_size,
                }
                for track, file in zip(params.tracklist.tracks, files, strict=True)
            ]
            with control.lock:
                control.checkpoint()
                update(
                    status="terminee",
                    result={
                        "traitement_id": treatment.id,
                        "pistes": tracks,
                        "archive_creee_le": archive_created_at.isoformat(),
                    },
                )
        except (AudioWorkCancelled, OSError, RuntimeError, ValueError) as error:
            failure = not isinstance(error, AudioWorkCancelled)
            if failure:
                logger.exception("Le traitement %s a échoué.", treatment.id)
            cleanup_failed = not self._cleanup(operation_id, treatment, account.identifier)
            code = (
                "CONFLIT_PUBLICATION" if isinstance(error, FileExistsError) else "TRAITEMENT_ECHOUE"
            )
            public_error = {"code": code} if failure else None
            if cleanup_failed:
                public_error = {"code": "NETTOYAGE_INCOMPLET", "cause": code}
            with control.lock:
                update(
                    status="echouee" if failure or cleanup_failed else "annulee",
                    error=public_error,
                )
        else:
            self._cleanup(operation_id, treatment, account.identifier, keep_published=True)

    def _publish(self, operation_id: str, location: str, target: Path, staged: Path) -> None:
        self.persistence.record_publication(operation_id, location, target, staged)
        target.hardlink_to(staged)

    def _cleanup(
        self, operation_id: str, treatment: Treatment, owner: str, *, keep_published: bool = False
    ) -> bool:
        if self.library_root is None or self.archive_root is None:
            logger.error("Les racines du traitement %s ne sont pas configurées.", treatment.id)
            return False
        personal = self.library_root / owner
        work = self.archive_root / "traitements" / treatment.id
        staging = personal / f".{treatment.id}"
        archive = self.archive_root / "archives" / f"{treatment.id}.zip"

        try:
            if not keep_published:
                for entry in self.persistence.publication_entries(operation_id):
                    target, staged = Path(entry.target), Path(entry.staged)
                    if entry.location == "archive":
                        valid = (
                            target == archive
                            and staged == work / "resultat.zip"
                            and _inside(target.parent, self.archive_root)
                            and _inside(staged, work)
                        )
                    else:
                        valid = (
                            _inside(target.parent, self.library_root)
                            and _inside(staged, staging)
                            and target.is_relative_to(personal)
                        )
                    if not valid:
                        raise OSError("Le journal ne correspond pas aux espaces du traitement.")
                    if target.is_symlink():
                        continue
                    try:
                        if target.samefile(staged):
                            target.unlink()
                    except FileNotFoundError:
                        if target.exists() and not staged.exists():
                            raise OSError("La preuve de publication est introuvable.") from None
                # Conserver les copies de preuve tant que le retrait des liens n'est pas terminé.
                self.persistence.clear_publication(operation_id)
            for path, root in ((work, self.archive_root), (staging, self.library_root)):
                if not _inside(path, root):
                    raise OSError("Le dossier à nettoyer contient un lien.")
                try:
                    shutil.rmtree(path)
                except FileNotFoundError:
                    if path.exists():
                        raise
            if keep_published:
                self.persistence.clear_publication(operation_id)
        except OSError:
            logger.exception("Le nettoyage du traitement %s a échoué.", treatment.id)
            return False
        return True

    def recover(self, operation: Operation) -> bool:
        if operation.treatment_link is None:
            return True
        treatment = self.persistence.get_treatment(operation.treatment_link.treatment_id)
        account = self.persistence.get_account(operation.owner_id)
        if treatment is None or account is None:
            logger.error("Impossible de retrouver le traitement de l'opération %s.", operation.id)
            return False
        return self._cleanup(
            operation.id,
            treatment,
            account.identifier,
            keep_published=operation.status == "terminee",
        )
