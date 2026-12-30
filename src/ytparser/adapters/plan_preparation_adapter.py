"""Préparer les plans et leurs écoutes hors des requêtes HTTP."""

import json
import logging
import shutil
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

from ytparser.adapters.audio_worker import AudioWorkCancelled, run_audio_work
from ytparser.adapters.operation_control import OperationControl
from ytparser.adapters.persistence import Operation, Persistence, Plan
from ytparser.adapters.planning_adapter import prepare_plan
from ytparser.adapters.ytdlpadapter import download_audio
from ytparser.core.audio_preview import AudioPreview
from ytparser.core.download import OutputFormat
from ytparser.core.plan_request import validate_no_redirected_url
from ytparser.core.planning import PreparedPlan

logger = logging.getLogger(__name__)


def _prepare_preview(url: str, target_dir: Path) -> AudioPreview:
    downloaded = download_audio(url, OutputFormat.M4A, target_dir)
    target = target_dir / "audio.m4a"
    downloaded.replace(target)
    return AudioPreview(target, datetime.now(UTC) + timedelta(hours=24))


class PlanPreparationService:
    def __init__(
        self,
        persistence: Persistence,
        preparer: Callable[..., PreparedPlan] | None = None,
        redirect_resolver: Callable[[str], str | None] | None = None,
        archive_root: Path | None = None,
        preview_preparer: Callable[[str, Path], AudioPreview] | None = None,
    ) -> None:
        self.persistence = persistence
        self.preparer = preparer
        self.redirect_resolver = redirect_resolver
        self.archive_root = archive_root.resolve() if archive_root is not None else None
        self.preview_preparer = preview_preparer

    def accept(
        self,
        owner_id: str,
        url: str,
        artist: str | None = None,
        refine: bool = False,
    ) -> tuple[Plan, Operation]:
        validated = validate_no_redirected_url(url, self.redirect_resolver)
        plan = self.persistence.create_plan(
            owner_id=owner_id,
            url=validated,
            metadata={
                "artiste_par_defaut": artist,
                "affinage": refine,
                "audio_ecoute": {"statut": "en_preparation"},
            },
        )
        operation = self.persistence.create_operation(
            owner_id=owner_id,
            plan_id=plan.id,
            operation_type="preparation_plan",
        )
        return plan, operation

    def execute(
        self,
        plan_id: str,
        operation_id: str,
        url: str,
        artist: str | None,
        refine: bool,
        control: OperationControl,
    ) -> None:
        try:
            if self.preparer is None:
                run = partial(prepare_plan, url, artist=artist, refine=refine)
                if self.archive_root is None:
                    prepared = run_audio_work(run, control.cancelled)
                else:
                    work = self.archive_root / "preparation-plans" / operation_id
                    if work.resolve() != work:
                        raise OSError("Le dossier de préparation contient un lien.")
                    work.mkdir(parents=True)
                    try:
                        prepared = run_audio_work(run, control.cancelled, work)
                    finally:
                        if not self._remove_preview(work):
                            raise OSError("Le dossier de préparation n'a pas été nettoyé.")
            else:
                prepared = self.preparer(url, artist=artist, refine=refine)
            control.checkpoint()
        except AudioWorkCancelled:
            raise
        except Exception:
            logger.exception("La préparation du plan %s a échoué.", plan_id)
            with control.lock:
                self.persistence.update_operation(
                    operation_id, status="echouee", error={"code": "PREPARATION_PLAN_ECHOUEE"}
                )
            return

        metadata = {
            "titre": prepared.title,
            "duree_secondes": prepared.duration,
            "source": prepared.source,
            "artiste_par_defaut": artist,
            "affinage": refine,
            "avertissements": list(prepared.warnings),
            "frontieres_affinees": [
                {
                    "avant_piste": boundary.track,
                    "origine_secondes": boundary.original,
                    "proposition_secondes": boundary.proposed,
                    "methode": boundary.method,
                    "avertissement": boundary.warning,
                }
                for boundary in prepared.as_boundaries()
            ],
        }
        self._finish_with_preview(plan_id, operation_id, url, metadata, control, prepared)

    def execute_preview(
        self, plan_id: str, operation_id: str, url: str, control: OperationControl
    ) -> None:
        plan = self.persistence.get_plan(plan_id)
        if plan is None:
            control.commit(
                partial(
                    self.persistence.update_operation,
                    operation_id,
                    status="echouee",
                    error={"code": "PLAN_INTROUVABLE"},
                )
            )
            return
        self._finish_with_preview(
            plan_id, operation_id, url, json.loads(plan.metadata_json), control, None
        )

    def mark_plan_cancelled(self, plan_id: str) -> None:
        plan = self.persistence.get_plan(plan_id)
        if plan is not None:
            metadata = json.loads(plan.metadata_json)
            metadata["audio_ecoute"] = {"statut": "indisponible"}
            self.persistence.update_plan(plan_id, metadata=metadata)

    def recover(self, operation: Operation) -> bool:
        if operation.operation_type not in {"preparation_plan", "preparation_audio_ecoute"}:
            return True
        if operation.plan_id is not None and operation.operation_type == "preparation_plan":
            if self.persistence.get_snapshot(operation.plan_id, 1) is None:
                self.mark_plan_cancelled(operation.plan_id)
        if self.archive_root is None:
            return True
        paths = (
            self.archive_root / "preparation-plans" / operation.id,
            self.archive_root / "audio-preview" / operation.id,
        )
        return all([self._remove_preview(path) for path in paths])

    def remove_audio(self, plan_id: str) -> bool:
        if self.archive_root is None:
            return True
        return self._remove_preview(self.archive_root / "audio-preview" / plan_id)

    def _finish_with_preview(
        self,
        plan_id: str,
        operation_id: str,
        url: str,
        metadata: dict,
        control: OperationControl,
        prepared: PreparedPlan | None,
    ) -> None:
        preview_dir = None
        published = False
        audio: dict[str, str] = {"statut": "indisponible"}
        error_code = None
        cleanup_failed = False
        try:
            control.checkpoint()
            if self.archive_root is None:
                audio["erreur"] = "Préparation non configurée."
                error_code = "AUDIO_ECOUTE_NON_CONFIGURE"
            else:
                final = self.archive_root / "audio-preview" / plan_id
                candidate = final.parent / operation_id
                if candidate.resolve() != candidate or final.resolve() != final:
                    raise OSError("Le dossier d'écoute contient un lien.")
                candidate.mkdir(parents=True)
                preview_dir = candidate
                try:
                    if self.preview_preparer is None:
                        preview = run_audio_work(
                            partial(_prepare_preview, url, preview_dir),
                            control.cancelled,
                            preview_dir,
                        )
                    else:
                        preview = self.preview_preparer(url, preview_dir)
                    control.checkpoint()
                    if final.exists():
                        shutil.rmtree(final)
                    preview_dir.rename(final)
                    preview_dir = final
                    published = True
                    audio = {"statut": "disponible", "expire_le": preview.expires_at.isoformat()}
                except AudioWorkCancelled:
                    raise
                except Exception:
                    logger.exception("La préparation de l'audio du plan %s a échoué.", plan_id)
                    audio["erreur"] = "La préparation de l'audio a échoué."
                    error_code = "AUDIO_ECOUTE_ECHOUE"
                    cleanup_failed = not self._remove_preview(preview_dir)
                    if not cleanup_failed:
                        preview_dir = None

            with control.lock:
                control.checkpoint()
                metadata["audio_ecoute"] = audio
                if cleanup_failed:
                    metadata["audio_ecoute"]["nettoyage"] = {
                        "statut": "echec",
                        "erreur": "Le nettoyage de l'audio a échoué.",
                    }
                    if prepared is None:
                        error_code = "NETTOYAGE_INCOMPLET"
                result = {"plan_id": plan_id, "audio_ecoute": metadata["audio_ecoute"]}
                if prepared is not None:
                    snapshot = self.persistence.create_snapshot(
                        plan_id=plan_id,
                        revision=1,
                        tracklist=prepared.tracklist.asdict(),
                        source=prepared.source,
                        warnings=list(prepared.warnings),
                    )
                    result["snapshot_id"] = snapshot.id
                self.persistence.update_plan(plan_id, metadata=metadata)
                if prepared is None and error_code is not None:
                    self.persistence.update_operation(
                        operation_id, status="echouee", error={"code": error_code}
                    )
                else:
                    self.persistence.update_operation(
                        operation_id, status="terminee", result=result
                    )
        except AudioWorkCancelled:
            if preview_dir is not None and not self._remove_preview(preview_dir):
                self.persistence.update_operation(
                    operation_id, status="echouee", error={"code": "NETTOYAGE_INCOMPLET"}
                )
                return
            if prepared is None and published:
                metadata["audio_ecoute"] = {"statut": "indisponible"}
                self.persistence.update_plan(plan_id, metadata=metadata)
            raise

    @staticmethod
    def _remove_preview(path: Path) -> bool:
        try:
            if path.resolve() != path:
                raise OSError("Le dossier à nettoyer contient un lien.")
            shutil.rmtree(path)
        except FileNotFoundError:
            return True
        except OSError:
            logger.exception("Le nettoyage de l'audio d'écoute a échoué.")
            return False
        return True
