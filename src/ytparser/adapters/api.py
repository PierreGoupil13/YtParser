"""HTTP interface for the guided API."""

import asyncio
import json
import logging
import re
from collections.abc import AsyncGenerator, Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import partial, wraps
from ipaddress import ip_address
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from ytparser.adapters.account_adapter import (
    AccountAdministrationService,
    ForbiddenAccountOperation,
)
from ytparser.adapters.archive_adapter import ArchiveService
from ytparser.adapters.audio_worker import AudioWorkCancelled
from ytparser.adapters.auth_adapter import LoginAttemptGuard, SessionService
from ytparser.adapters.operation_control import OperationControl
from ytparser.adapters.persistence import (
    AccountCreationError,
    AccountDeletion,
    AccountDeletionConflict,
    Operation,
    Persistence,
    PlanNotFoundError,
    PlanUnavailableError,
    RevisionConflictError,
    TreatmentNotFoundError,
    TreatmentRetryError,
)
from ytparser.adapters.plan_preparation_adapter import PlanPreparationService
from ytparser.adapters.treatment_adapter import TreatmentService
from ytparser.core.auth import (
    PasswordValidationError,
    hash_password,
    verify_password,
)
from ytparser.core.models import Track, Tracklist
from ytparser.core.plan_request import PlanUrlError
from ytparser.core.processing import ProcessingParams
from ytparser.core.server_config import DEFAULT_ARCHIVE_TTL_DAYS

logger = logging.getLogger(__name__)


class LoginRequest(BaseModel):
    identifiant: str
    mot_de_passe: str


class CreateAccountRequest(BaseModel):
    identifiant: str
    mot_de_passe: str
    role: Literal["user", "admin"] = "user"


class ChangePasswordRequest(BaseModel):
    ancien_mot_de_passe: str
    nouveau_mot_de_passe: str


class ResetPasswordRequest(BaseModel):
    nouveau_mot_de_passe: str


class CreatePlanRequest(BaseModel):
    url: str
    artiste_par_defaut: str | None = None
    affinage: bool = False


class TrackInput(BaseModel):
    number: int
    start: float
    end: float
    title: str
    artist: str


class SaveTracklistRequest(BaseModel):
    revision: int
    pistes: list[TrackInput]


class StartTreatmentRequest(BaseModel):
    plan_id: str
    revision: int
    album: str
    format: str


def _operation_response(operation: Operation) -> dict[str, object]:
    result = json.loads(operation.result_json) or None
    treatment = operation.treatment_link
    error = None
    if operation.error_json is not None:
        code = json.loads(operation.error_json)["code"]
        messages = {
            "PREPARATION_PLAN_ECHOUEE": "La préparation du plan a échoué.",
            "AUDIO_ECOUTE_NON_CONFIGURE": "La préparation de l'audio n'est pas configurée.",
            "AUDIO_ECOUTE_ECHOUE": "La préparation de l'audio a échoué.",
            "PLAN_INTROUVABLE": "Plan introuvable.",
            "COMPTE_INTROUVABLE": "Compte introuvable.",
            "TRAITEMENT_NON_CONFIGURE": "LIBRARY_ROOT et ARCHIVE_ROOT sont requis.",
            "TRAITEMENT_ECHOUE": "Le traitement a échoué.",
            "CONFLIT_PUBLICATION": "Une piste de destination existe déjà.",
            "NETTOYAGE_INCOMPLET": "Le nettoyage de l'opération est incomplet.",
            "OPERATION_INTERROMPUE": "Le serveur a été interrompu pendant l'opération.",
        }
        error = {"code": code, "message": messages.get(code, "L'opération a échoué.")}
    return {
        "id": operation.id,
        "type": operation.operation_type,
        "statut": "en_attente" if operation.status == "attente" else operation.status,
        "etape": operation.step,
        "plan_id": operation.plan_id,
        "traitement_id": treatment.treatment_id if treatment else None,
        "resultat": result,
        "erreur": error,
        "nettoyage": (
            "incomplet"
            if error is not None and error["code"] == "NETTOYAGE_INCOMPLET"
            else "termine"
            if treatment is not None and operation.status in {"annulee", "echouee"}
            else None
        ),
    }


def create_app(
    persistence: Persistence,
    library_root: Path | None = None,
    session_ttl_hours: int = 168,
    trusted_proxies: tuple[str, ...] = (),
    secure_cookies: bool = False,
    plan_preparer=None,
    redirect_resolver=None,
    archive_root: Path | None = None,
    preview_preparer=None,
    treatment_preparer: Callable[[str, ProcessingParams, Path], tuple[Path, ...]] | None = None,
    archive_ttl_days: int = DEFAULT_ARCHIVE_TTL_DAYS,
    archive_clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> FastAPI:
    sessions = SessionService(persistence, ttl_hours=session_ttl_hours)
    login_attempts = LoginAttemptGuard()
    session_cookie = "__Host-session" if secure_cookies else "session"
    csrf_cookie_name = "__Host-csrf" if secure_cookies else "csrf"
    proxy_addresses = {ip_address(proxy) for proxy in trusted_proxies}
    proxy_hosts = {str(proxy) for proxy in proxy_addresses}
    administration = AccountAdministrationService(persistence, library_root)
    preparation = PlanPreparationService(
        persistence,
        preparer=plan_preparer,
        redirect_resolver=redirect_resolver,
        archive_root=archive_root,
        preview_preparer=preview_preparer,
    )
    treatments = TreatmentService(
        persistence, library_root, archive_root, treatment_preparer, archive_clock
    )
    archives = ArchiveService(persistence, archive_root, archive_ttl_days, archive_clock)
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ytparser-operation")
    controls: dict[str, OperationControl] = {}
    controls_lock = Lock()
    submissions_lock = Lock()

    def serialize_submission[**P, T](route: Callable[P, T]) -> Callable[P, T]:
        @wraps(route)
        def serialized(*args: P.args, **kwargs: P.kwargs) -> T:
            with submissions_lock:
                return route(*args, **kwargs)

        return serialized

    def recover_operations() -> None:
        persistence.fail_interrupted_deletions()
        for operation in persistence.pending_cleanup():
            if operation.treatment_link is not None and treatments.recover(operation):
                original = json.loads(operation.error_json or "{}")
                persistence.update_operation(
                    operation.id,
                    status="echouee",
                    error={"code": original.get("cause", "OPERATION_INTERROMPUE")},
                )
        for operation in persistence.completed_publications():
            if not treatments.recover(operation):
                logger.error("Les fichiers temporaires de %s restent à nettoyer.", operation.id)
        for operation in persistence.interrupted_operations():
            cleaned = treatments.recover(operation)
            if operation.plan_id is not None:
                cleaned = preparation.recover(operation) and cleaned
            persistence.update_operation(
                operation.id,
                status="echouee",
                error={"code": "OPERATION_INTERROMPUE" if cleaned else "NETTOYAGE_INCOMPLET"},
            )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await asyncio.to_thread(recover_operations)
        await asyncio.to_thread(archives.sweep)
        stop = asyncio.Event()

        async def sweep_archives() -> None:
            while not stop.is_set():
                try:
                    await asyncio.wait_for(stop.wait(), timeout=60)
                except TimeoutError:
                    await asyncio.to_thread(archives.sweep)

        sweeper = asyncio.create_task(sweep_archives())
        try:
            yield
        finally:
            stop.set()
            try:
                await sweeper
            finally:
                await asyncio.to_thread(executor.shutdown)

    app = FastAPI(lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, error: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"champ": ".".join(map(str, issue["loc"])), "message": "Valeur invalide."}
                    for issue in error.errors()
                ],
            },
        )

    def enqueue(operation: Operation, run: Callable[[OperationControl], None]) -> None:
        operation_id = operation.id
        control = OperationControl()

        def execute() -> None:
            try:
                control.commit(
                    partial(
                        persistence.update_operation,
                        operation_id,
                        status="en_cours",
                        step=operation.operation_type,
                    )
                )
                run(control)
            except AudioWorkCancelled:
                if operation.operation_type == "preparation_plan" and operation.plan_id is not None:
                    preparation.mark_plan_cancelled(operation.plan_id)
                persistence.update_operation(operation_id, status="annulee")

        def report_failure(future: Future[None]) -> None:
            try:
                if (error := future.exception()) is not None:
                    logger.error("L'opération %s a échoué.", operation_id, exc_info=error)
                    with control.lock:
                        persistence.update_operation(
                            operation_id,
                            status="echouee",
                            error={"code": "OPERATION_ECHOUEE"},
                        )
            finally:
                with controls_lock:
                    controls.pop(operation_id)

        with controls_lock:
            controls[operation_id] = control
        executor.submit(execute).add_done_callback(report_failure)

    def cancel_if_running(operation_id: str) -> bool:
        with controls_lock:
            control = controls.get(operation_id)
        if control is None:
            return False
        with control.lock:
            operation = persistence.get_operation(operation_id)
            if operation is None or operation.status not in {
                "attente",
                "en_cours",
                "annulation_en_cours",
            }:
                return False
            if not control.cancelled.is_set():
                persistence.update_operation(
                    operation_id, status="annulation_en_cours", step=operation.step
                )
                control.cancelled.set()
        return True

    def execute_deletion(job: AccountDeletion, cancelled: set[str]) -> None:
        try:
            for operation in persistence.list_operations(job.account_id):
                if operation.status in {"attente", "en_cours", "annulation_en_cours"}:
                    persistence.mark_deletion_failed(job.id, "ANNULATION_ECHOUEE")
                    return
                if operation.id in cancelled and operation.status != "annulee":
                    code = json.loads(operation.error_json or "{}").get("code")
                    persistence.mark_deletion_failed(
                        job.id,
                        code if code == "NETTOYAGE_INCOMPLET" else "ANNULATION_ECHOUEE",
                    )
                    return
                if not treatments.recover(operation) or not preparation.recover(operation):
                    persistence.mark_deletion_failed(job.id, "NETTOYAGE_INCOMPLET")
                    return
                if operation.treatment_link is not None and operation.status == "terminee":
                    archives.remove(operation.treatment_link.treatment_id)
            for plan_id in persistence.account_plan_ids(job.account_id):
                if not preparation.remove_audio(plan_id):
                    persistence.mark_deletion_failed(job.id, "NETTOYAGE_INCOMPLET")
                    return
            persistence.complete_account_deletion(job)
        except OSError:
            logger.exception("Le nettoyage du compte de l'opération %s a échoué.", job.id)
            persistence.mark_deletion_failed(job.id, "NETTOYAGE_INCOMPLET")

    def report_deletion_failure(job_id: str, future: Future[None]) -> None:
        if (error := future.exception()) is not None:
            logger.error("La suppression %s a échoué.", job_id, exc_info=error)
            persistence.mark_deletion_failed(job_id, "SUPPRESSION_ECHOUEE")

    @app.middleware("http")
    async def verify_origin_and_csrf(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            expected = f"{request.url.scheme}://{request.url.netloc}"
            if origin != expected:
                return JSONResponse(status_code=403, content={"detail": "Origine refusée."})
            if request.method != "POST" or request.url.path != "/api/session":
                csrf_cookie = request.cookies.get(csrf_cookie_name)
                csrf_header = request.headers.get("x-csrf-token")
                if not csrf_cookie or csrf_header != csrf_cookie:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Jeton CSRF invalide."},
                    )
        return await call_next(request)

    def current_session(request: Request):
        token = request.cookies.get(session_cookie)
        if token is None:
            return None
        return sessions.get(token)

    @app.post("/api/session")
    def login(payload: LoginRequest, response: Response, request: Request):
        direct_address = request.client.host if request.client is not None else "unknown"
        address = direct_address
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded is not None and direct_address in proxy_hosts:
            try:
                chain = [ip_address(item.strip()) for item in forwarded.split(",")]
            except ValueError:
                pass
            else:
                address = str(
                    next(
                        (item for item in reversed(chain) if item not in proxy_addresses), chain[0]
                    )
                )
        remaining = login_attempts.remaining_seconds(address)
        if remaining:
            raise HTTPException(
                status_code=429,
                detail={"message": "Tentatives bloquées.", "delai_secondes": remaining},
            )
        logged_in = sessions.login(payload.identifiant, payload.mot_de_passe)
        if logged_in is None:
            login_attempts.record_failure(address)
            raise HTTPException(status_code=401, detail="Identifiants invalides.")
        login_attempts.record_success(address)
        token, session = logged_in
        csrf_token = token_urlsafe(32)
        response.set_cookie(
            key=session_cookie,
            value=token,
            httponly=True,
            samesite="strict",
            secure=secure_cookies,
            path="/",
        )
        response.set_cookie(
            key=csrf_cookie_name,
            value=csrf_token,
            httponly=False,
            samesite="strict",
            secure=secure_cookies,
            path="/",
        )
        return {
            "identifiant": session.identifier,
            "role": session.role,
            "expire_le": session.expires_at.isoformat(),
        }

    @app.get("/api/session")
    def get_session(request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        return {
            "identifiant": session.identifier,
            "role": session.role,
            "expire_le": session.expires_at.isoformat(),
        }

    @app.delete("/api/session")
    def logout(request: Request):
        token = request.cookies.get(session_cookie)
        if token is not None:
            sessions.logout(token)
        return {"status": "deconnectee"}

    @app.delete("/api/sessions")
    def logout_all(request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        sessions.logout_all(session.account_id)
        return {"status": "deconnectees"}

    @app.post("/api/session/mot-de-passe")
    def change_password(payload: ChangePasswordRequest, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        account = persistence.get_account(session.account_id)
        if account is None or account.password_hash is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        if not verify_password(account.password_hash, payload.ancien_mot_de_passe):
            raise HTTPException(status_code=401, detail="Mot de passe actuel invalide.")
        try:
            password_hash = hash_password(payload.nouveau_mot_de_passe)
        except PasswordValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        persistence.set_password_hash(account.id, password_hash)
        sessions.logout_all(account.id)
        return {"status": "mot_de_passe_modifie"}

    @app.post("/api/utilisateurs/{account_id}/reinitialisation-mot-de-passe")
    def reset_password(account_id: str, payload: ResetPasswordRequest, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        if session.role != "admin":
            raise HTTPException(status_code=403, detail="Réservé aux administrateurs.")
        account = persistence.get_account(account_id)
        if account is None:
            raise HTTPException(status_code=404, detail="Compte introuvable.")
        try:
            password_hash = hash_password(payload.nouveau_mot_de_passe)
        except PasswordValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        persistence.set_password_hash(account.id, password_hash)
        sessions.logout_all(account.id)
        return {"status": "mot_de_passe_reinitialise"}

    @app.post("/api/utilisateurs", status_code=201)
    def create_user(payload: CreateAccountRequest, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        try:
            account = administration.create(
                session.role,
                payload.identifiant,
                payload.mot_de_passe,
                payload.role,
            )
        except ForbiddenAccountOperation as error:
            raise HTTPException(status_code=403, detail=str(error)) from error
        except AccountCreationError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return {"id": account.id, "identifiant": account.identifier, "role": account.role}

    @app.get("/api/utilisateurs")
    def list_users(request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        try:
            accounts = administration.list(session.role)
        except ForbiddenAccountOperation as error:
            raise HTTPException(status_code=403, detail=str(error)) from error
        return [
            {"id": account.id, "identifiant": account.identifier, "role": account.role}
            for account in accounts
        ]

    @app.delete("/api/utilisateurs/{account_id}", status_code=202)
    def delete_user(account_id: str, request: Request):
        with submissions_lock:
            session = current_session(request)
            if session is None:
                raise HTTPException(status_code=401, detail="Session invalide.")
            if session.role != "admin":
                raise HTTPException(status_code=403, detail="Réservé aux administrateurs.")
            try:
                job = persistence.request_account_deletion(account_id)
            except AccountDeletionConflict as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
            if job is None:
                raise HTTPException(status_code=404, detail="Compte introuvable.")
            sessions.logout_all(account_id)
            cancelled = {
                operation.id
                for operation in persistence.list_operations(account_id)
                if cancel_if_running(operation.id)
            }
            executor.submit(execute_deletion, job, cancelled).add_done_callback(
                partial(report_deletion_failure, job.id)
            )
        return {"operation_id": job.id, "statut": "en_attente"}

    @app.get("/api/suppressions/{job_id}")
    def get_account_deletion(job_id: str, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        if session.role != "admin":
            raise HTTPException(status_code=403, detail="Réservé aux administrateurs.")
        job = persistence.get_account_deletion(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Suppression introuvable.")
        return {
            "id": job.id,
            "statut": job.status,
            "erreur": {"code": job.error} if job.error is not None else None,
        }

    @app.post("/api/plans", status_code=202)
    @serialize_submission
    def create_plan(
        payload: CreatePlanRequest,
        request: Request,
    ):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        try:
            plan, operation = preparation.accept(
                owner_id=session.account_id,
                url=payload.url,
                artist=payload.artiste_par_defaut,
                refine=payload.affinage,
            )
        except PlanUrlError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

        enqueue(
            operation,
            partial(
                preparation.execute,
                plan.id,
                operation.id,
                plan.url,
                payload.artiste_par_defaut,
                payload.affinage,
            ),
        )
        return {
            "operation_id": operation.id,
            "plan_id": plan.id,
            "statut": "en_attente",
        }

    @app.get("/api/operations")
    def list_operations(request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        return [
            _operation_response(operation)
            for operation in persistence.list_operations(session.account_id)
        ]

    @app.get("/api/operations/{operation_id}")
    def get_operation(operation_id: str, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        operation = persistence.get_operation(operation_id)
        if operation is None or operation.owner_id != session.account_id:
            raise HTTPException(status_code=404, detail="Opération introuvable.")
        return _operation_response(operation)

    @app.post("/api/operations/{operation_id}/annulation", status_code=202)
    def cancel_operation(operation_id: str, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        operation = persistence.get_operation(operation_id)
        if operation is None or operation.owner_id != session.account_id:
            raise HTTPException(status_code=404, detail="Opération introuvable.")
        conflict = HTTPException(
            status_code=409,
            detail={"code": "ANNULATION_TROP_TARDIVE", "message": "Opération non annulable."},
        )
        if not cancel_if_running(operation_id):
            raise conflict
        return {"operation_id": operation_id, "statut": "annulation_en_cours"}

    @app.get("/api/plans/{plan_id}")
    def get_plan(plan_id: str, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        plan = persistence.get_plan(plan_id)
        if plan is None or plan.owner_id != session.account_id:
            raise HTTPException(status_code=404, detail="Plan introuvable.")
        metadata = json.loads(plan.metadata_json)
        snapshot = persistence.get_snapshot(plan_id, plan.revision)
        tracklist = json.loads(snapshot.tracklist_json) if snapshot else {"tracks": []}
        return {
            "id": plan.id,
            "revision": plan.revision,
            "video": {
                "titre": metadata.get("titre", ""),
                "duree_secondes": metadata.get("duree_secondes", 0.0),
            },
            "source": metadata.get("source", snapshot.source if snapshot else ""),
            "pistes": tracklist.get("tracks", []),
            "frontieres_affinees": metadata.get("frontieres_affinees", []),
            "avertissements": metadata.get("avertissements", []),
            "affinage": metadata.get("affinage", False),
            "audio_ecoute": metadata.get(
                "audio_ecoute",
                {"statut": "non_disponible"},
            ),
        }

    @app.get("/api/plans/{plan_id}/audio")
    def get_plan_audio(
        plan_id: str,
        request: Request,
    ):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        plan = persistence.get_plan(plan_id)
        if plan is None or plan.owner_id != session.account_id:
            raise HTTPException(status_code=404, detail="Audio introuvable.")
        if archive_root is None:
            raise HTTPException(status_code=404, detail="Audio indisponible.")
        metadata = json.loads(plan.metadata_json)
        preview = metadata.get("audio_ecoute", {})
        expires_text = preview.get("expire_le")
        if preview.get("statut") != "disponible" or not expires_text:
            raise HTTPException(status_code=404, detail="Audio indisponible.")
        expires_at = datetime.fromisoformat(expires_text.replace("Z", "+00:00"))
        if expires_at <= datetime.now(UTC):
            cleanup_error = None
            try:
                path = archive_root / "audio-preview" / plan_id / "audio.m4a"
                if path.exists():
                    path.unlink()
                preview_dir = path.parent
                if preview_dir.exists() and not any(preview_dir.iterdir()):
                    preview_dir.rmdir()
            except OSError as error:
                cleanup_error = str(error)
            metadata["audio_ecoute"] = {
                "statut": "expire",
                "expire_le": expires_text,
                "nettoyage": (
                    {"statut": "echec", "erreur": cleanup_error}
                    if cleanup_error
                    else {"statut": "termine"}
                ),
            }
            persistence.update_plan(plan_id, metadata=metadata)
            raise HTTPException(status_code=410, detail="Audio expiré.")

        path = archive_root / "audio-preview" / plan_id / "audio.m4a"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Audio indisponible.")

        range_header = request.headers.get("range")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            size = path.stat().st_size
            if not match:
                raise HTTPException(
                    status_code=416,
                    detail="Plage d'octets invalide.",
                    headers={"Content-Range": f"bytes */{size}"},
                )
            start_text, end_text = match.groups()
            if not start_text and not end_text:
                raise HTTPException(
                    status_code=416,
                    detail="Plage d'octets invalide.",
                    headers={"Content-Range": f"bytes */{size}"},
                )
            if start_text:
                start = int(start_text)
                end = int(end_text) if end_text else size - 1
                end = min(end, size - 1)
            else:
                suffix = int(end_text)
                if suffix <= 0:
                    raise HTTPException(
                        status_code=416,
                        detail="Plage d'octets invalide.",
                        headers={"Content-Range": f"bytes */{size}"},
                    )
                start = max(size - suffix, 0)
                end = size - 1
            if start >= size or start > end:
                raise HTTPException(
                    status_code=416,
                    detail="Plage d'octets invalide.",
                    headers={"Content-Range": f"bytes */{size}"},
                )

            def chunks():
                with path.open("rb") as stream:
                    stream.seek(start)
                    remaining = end - start + 1
                    while remaining:
                        data = stream.read(min(64 * 1024, remaining))
                        if not data:
                            break
                        remaining -= len(data)
                        yield data

            return StreamingResponse(
                chunks(),
                status_code=206,
                media_type="audio/mp4",
                headers={
                    "Content-Length": str(end - start + 1),
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{end}/{size}",
                },
            )

        return FileResponse(path, media_type="audio/mp4", filename=None)

    @app.post("/api/plans/{plan_id}/audio", status_code=202)
    @serialize_submission
    def reprepare_plan_audio(
        plan_id: str,
        request: Request,
    ):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        plan = persistence.get_plan(plan_id)
        if plan is None or plan.owner_id != session.account_id:
            raise HTTPException(status_code=404, detail="Plan introuvable.")
        operation = persistence.create_operation(
            owner_id=session.account_id,
            plan_id=plan.id,
            operation_type="preparation_audio_ecoute",
            status="attente",
        )
        enqueue(
            operation,
            partial(preparation.execute_preview, plan.id, operation.id, plan.url),
        )
        return {
            "operation_id": operation.id,
            "statut": "en_attente",
        }

    @app.put("/api/plans/{plan_id}/pistes")
    @serialize_submission
    def save_plan_tracklist(
        plan_id: str,
        payload: SaveTracklistRequest,
        request: Request,
    ):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        plan = persistence.get_plan(plan_id)
        if plan is None or plan.owner_id != session.account_id:
            raise HTTPException(status_code=404, detail="Plan introuvable.")
        if payload.revision != plan.revision:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "REVISION_PERIME",
                    "revision_courante": plan.revision,
                },
            )

        try:
            tracklist = Tracklist(
                tuple(
                    Track(
                        number=item.number,
                        start=item.start,
                        end=item.end,
                        title=item.title,
                        artist=item.artist,
                    )
                    for item in payload.pistes
                )
            )
            snapshot = persistence.save_tracklist(
                session.account_id, plan_id, payload.revision, tracklist
            )
        except PlanNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except RevisionConflictError as error:
            raise HTTPException(
                status_code=409,
                detail={"code": "REVISION_PERIME", "revision_courante": error.current},
            ) from error
        except (TypeError, ValueError) as error:
            raise HTTPException(
                status_code=422,
                detail={"champ": "pistes", "message": str(error)},
            ) from error
        return {
            "revision": snapshot.revision,
            "snapshot_id": snapshot.id,
            "pistes": tracklist.asdict()["tracks"],
        }

    @app.post("/api/traitements", status_code=202)
    @serialize_submission
    def start_treatment(payload: StartTreatmentRequest, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        if payload.format not in {"m4a", "mp3", "opus"}:
            raise HTTPException(
                status_code=422,
                detail={"champ": "format", "message": "Format attendu: m4a, mp3 ou opus."},
            )
        try:
            treatment, operation = persistence.start_treatment(
                session.account_id, payload.plan_id, payload.revision, payload.album, payload.format
            )
        except PlanNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except RevisionConflictError as error:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "REVISION_PERIME",
                    "revision_courante": error.current,
                },
            ) from error
        except PlanUnavailableError as error:
            raise HTTPException(
                status_code=422,
                detail={"champ": "plan", "message": str(error)},
            ) from error
        enqueue(operation, partial(treatments.execute, treatment, operation.id))
        return {
            "traitement_id": treatment.id,
            "operation_id": operation.id,
            "statut": "en_attente",
        }

    @app.post("/api/traitements/{treatment_id}/relances", status_code=202)
    @serialize_submission
    def retry_treatment(treatment_id: str, request: Request):
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        try:
            treatment, operation = persistence.retry_treatment(session.account_id, treatment_id)
        except TreatmentNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except TreatmentRetryError as error:
            raise HTTPException(
                status_code=409, detail={"code": error.code, "message": str(error)}
            ) from error
        enqueue(operation, partial(treatments.execute, treatment, operation.id))
        return {
            "traitement_id": treatment.id,
            "operation_id": operation.id,
            "statut": "en_attente",
        }

    def treatment_result(treatment_id: str, request: Request) -> tuple[dict, dict, Path | None]:
        session = current_session(request)
        if session is None:
            raise HTTPException(status_code=401, detail="Session invalide.")
        operation = persistence.get_treatment_result(session.account_id, treatment_id)
        if operation is None:
            raise HTTPException(status_code=404, detail="Résultat introuvable.")
        try:
            return archives.inspect(operation)
        except LookupError as error:
            raise HTTPException(status_code=404, detail="Résultat introuvable.") from error

    @app.get("/api/traitements/{treatment_id}/fichiers")
    def get_treatment_files(treatment_id: str, request: Request):
        result, archive, _ = treatment_result(treatment_id, request)
        return {
            "traitement_id": treatment_id,
            "pistes": result["pistes"],
            "archive": archive,
        }

    @app.get("/api/traitements/{treatment_id}/archive")
    def get_treatment_archive(treatment_id: str, request: Request):
        _, archive, path = treatment_result(treatment_id, request)
        if archive["statut"] == "expire":
            raise HTTPException(status_code=410, detail="Archive expirée.")
        if path is None:
            raise HTTPException(status_code=404, detail="Archive introuvable.")
        return FileResponse(path, media_type="application/zip", filename="pistes.zip")

    return app
