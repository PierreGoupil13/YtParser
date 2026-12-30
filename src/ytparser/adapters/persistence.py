"""SQLite persistence for the guided API using SQLAlchemy."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    delete,
    func,
    select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from ytparser.core.auth import validate_identifier
from ytparser.core.models import Tracklist


class AccountCreationError(ValueError):
    """A new account conflicts with existing state."""


class PlanUnavailableError(ValueError):
    """Le plan n'est pas accessible ou n'a pas encore de tracklist."""


class PlanNotFoundError(PlanUnavailableError):
    """Le plan n'appartient pas au compte demandeur."""


class RevisionConflictError(ValueError):
    def __init__(self, current: int) -> None:
        self.current = current
        super().__init__("La révision du plan est périmée.")


class TreatmentNotFoundError(ValueError):
    """Le traitement n'appartient pas au compte demandeur."""


class TreatmentRetryError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


class AccountDeletionConflict(ValueError):
    """Un compte ne peut pas être supprimé dans son état actuel."""


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    identifier: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(32), default="user")
    password_hash: Mapped[str | None] = mapped_column(Text, default=None)
    plans: Mapped[list["Plan"]] = relationship(back_populates="owner", cascade="all")


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    url: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    owner: Mapped[Account] = relationship(back_populates="plans")
    snapshots: Mapped[list["PlanSnapshot"]] = relationship(back_populates="plan", cascade="all")
    operations: Mapped[list["Operation"]] = relationship(back_populates="plan")
    treatments: Mapped[list["Treatment"]] = relationship(back_populates="plan")


class Treatment(Base):
    __tablename__ = "treatments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), index=True)
    frozen_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="attente")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    plan: Mapped[Plan] = relationship(back_populates="treatments")


class PlanSnapshot(Base):
    __tablename__ = "plan_snapshots"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    tracklist_json: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32), default="")
    warnings_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    plan: Mapped[Plan] = relationship(back_populates="snapshots")


class Operation(Base):
    __tablename__ = "operations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    plan_id: Mapped[str | None] = mapped_column(ForeignKey("plans.id"), index=True, default=None)
    operation_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="attente")
    step: Mapped[str | None] = mapped_column(String(64), default=None)
    error_json: Mapped[str | None] = mapped_column(Text, default=None)
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    plan: Mapped[Plan | None] = relationship(back_populates="operations")
    treatment_link: Mapped["TreatmentOperation | None"] = relationship(
        lazy="joined", cascade="all, delete-orphan"
    )


class TreatmentOperation(Base):
    __tablename__ = "treatment_operations"

    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), primary_key=True)
    treatment_id: Mapped[str] = mapped_column(ForeignKey("treatments.id"), unique=True)


class PublicationEntry(Base):
    __tablename__ = "publication_entries"

    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), primary_key=True)
    target: Mapped[str] = mapped_column(Text, primary_key=True)
    staged: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(String(32))


class AccountDeletion(Base):
    __tablename__ = "account_deletions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(64), default=None)


class Persistence:
    """Create and query stable API records in a SQLite database."""

    def __init__(self, database_path: Path) -> None:
        if not database_path.is_absolute():
            raise ValueError("The SQLite database path must be absolute.")
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine: Engine = create_engine(
            f"sqlite:///{database_path.as_posix()}",
            future=True,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
            autoflush=False,
        )

    def close(self) -> None:
        self.engine.dispose()

    def create_account(
        self,
        identifier: str,
        role: str = "user",
        password_hash: str | None = None,
        account_id: str | None = None,
        library_root: Path | None = None,
    ) -> Account:
        identifier = validate_identifier(identifier)
        with self.session_factory() as session:
            existing = session.scalar(
                select(Account).where(Account.identifier.collate("NOCASE") == identifier)
            )
            if existing is not None:
                raise AccountCreationError("Cet identifiant est déjà utilisé.")

        account = Account(
            id=account_id or f"user_{uuid4().hex}",
            identifier=identifier,
            role=role,
            password_hash=password_hash,
        )
        if library_root is not None:
            personal_folder = library_root / identifier
            if personal_folder.exists():
                raise AccountCreationError(
                    f"La bibliothèque personnelle existe déjà : {identifier}"
                )
        with self.session_factory() as session:
            session.add(account)
            session.commit()
            session.refresh(account)
            return account

    def get_account(self, account_id: str) -> Account | None:
        with self.session_factory() as session:
            return session.scalar(select(Account).where(Account.id == account_id))

    def get_account_by_identifier(self, identifier: str) -> Account | None:
        with self.session_factory() as session:
            return session.scalar(select(Account).where(Account.identifier == identifier.lower()))

    def account_is_deleting(self, account_id: str) -> bool:
        with self.session_factory() as session:
            return (
                session.scalar(
                    select(AccountDeletion.id).where(AccountDeletion.account_id == account_id)
                )
                is not None
            )

    def request_account_deletion(self, account_id: str) -> AccountDeletion | None:
        with self.session_factory.begin() as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            target = session.get(Account, account_id)
            if target is None:
                return None
            job = session.scalar(
                select(AccountDeletion).where(AccountDeletion.account_id == account_id)
            )
            if job is not None and job.status != "echouee":
                raise AccountDeletionConflict("La suppression est déjà en cours.")
            if target.role == "admin":
                remaining = session.scalar(
                    select(func.count())
                    .select_from(Account)
                    .where(
                        Account.role == "admin",
                        Account.id != account_id,
                        Account.id.not_in(select(AccountDeletion.account_id)),
                    )
                )
                if not remaining:
                    raise AccountDeletionConflict(
                        "Le dernier administrateur ne peut pas être supprimé."
                    )
            if job is None:
                job = AccountDeletion(
                    id=f"suppression_{uuid4().hex}", account_id=account_id, status="en_attente"
                )
                session.add(job)
            else:
                job.status = "en_attente"
                job.error = None
            return job

    def get_account_deletion(self, job_id: str) -> AccountDeletion | None:
        with self.session_factory() as session:
            return session.get(AccountDeletion, job_id)

    def mark_deletion_failed(self, job_id: str, error: str) -> None:
        with self.session_factory.begin() as session:
            job = session.get(AccountDeletion, job_id)
            if job is None:
                raise LookupError("Suppression introuvable.")
            job.error = error
            job.status = "echouee"

    def fail_interrupted_deletions(self) -> None:
        with self.session_factory.begin() as session:
            for job in session.scalars(
                select(AccountDeletion).where(AccountDeletion.status == "en_attente")
            ):
                job.error = "OPERATION_INTERROMPUE"
                job.status = "echouee"

    def complete_account_deletion(self, job: AccountDeletion) -> None:
        owner = job.account_id
        with self.session_factory.begin() as session:
            plans = select(Plan.id).where(Plan.owner_id == owner)
            operations = select(Operation.id).where(Operation.owner_id == owner)
            session.execute(
                delete(PublicationEntry).where(PublicationEntry.operation_id.in_(operations))
            )
            session.execute(
                delete(TreatmentOperation).where(TreatmentOperation.operation_id.in_(operations))
            )
            session.execute(delete(Operation).where(Operation.owner_id == owner))
            session.execute(delete(Treatment).where(Treatment.owner_id == owner))
            session.execute(delete(PlanSnapshot).where(PlanSnapshot.plan_id.in_(plans)))
            session.execute(delete(Plan).where(Plan.owner_id == owner))
            session.execute(delete(Account).where(Account.id == owner))
            stored = session.get(AccountDeletion, job.id)
            if stored is None:
                raise LookupError("Suppression introuvable.")
            stored.status = "terminee"

    def account_plan_ids(self, account_id: str) -> list[str]:
        with self.session_factory() as session:
            return list(session.scalars(select(Plan.id).where(Plan.owner_id == account_id)))

    def account_identifiers(self) -> set[str]:
        with self.session_factory() as session:
            return set(session.scalars(select(Account.identifier)))

    def set_password_hash(self, account_id: str, password_hash: str) -> bool:
        with self.session_factory() as session:
            account = session.get(Account, account_id)
            if account is None:
                return False
            account.password_hash = password_hash
            session.commit()
            return True

    def count_accounts(self) -> int:
        with self.session_factory() as session:
            return int(session.scalar(select(func.count()).select_from(Account)) or 0)

    def create_plan(
        self,
        owner_id: str,
        url: str,
        metadata: Any | None = None,
        plan_id: str | None = None,
    ) -> Plan:
        plan = Plan(
            id=plan_id or f"plan_{uuid4().hex}",
            owner_id=owner_id,
            url=url,
            metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
        )
        with self.session_factory() as session:
            session.add(plan)
            session.commit()
            session.refresh(plan)
            return plan

    def get_plan(self, plan_id: str) -> Plan | None:
        with self.session_factory() as session:
            return session.scalar(select(Plan).where(Plan.id == plan_id))

    def create_snapshot(
        self,
        plan_id: str,
        revision: int,
        tracklist: Any,
        source: str = "",
        warnings: Any | None = None,
        snapshot_id: str | None = None,
    ) -> PlanSnapshot:
        snapshot = PlanSnapshot(
            id=snapshot_id or f"snapshot_{uuid4().hex}",
            plan_id=plan_id,
            revision=revision,
            tracklist_json=json.dumps(tracklist, ensure_ascii=False),
            source=source,
            warnings_json=json.dumps(warnings or [], ensure_ascii=False),
        )
        with self.session_factory() as session:
            session.add(snapshot)
            session.commit()
            session.refresh(snapshot)
            return snapshot

    def get_snapshots(self, plan_id: str) -> list[PlanSnapshot]:
        with self.session_factory() as session:
            statement = (
                select(PlanSnapshot)
                .where(PlanSnapshot.plan_id == plan_id)
                .order_by(PlanSnapshot.created_at, PlanSnapshot.revision)
            )
            return list(session.scalars(statement))

    def get_snapshot(self, plan_id: str, revision: int) -> PlanSnapshot | None:
        with self.session_factory() as session:
            return session.scalar(
                select(PlanSnapshot).where(
                    PlanSnapshot.plan_id == plan_id, PlanSnapshot.revision == revision
                )
            )

    def save_tracklist(
        self, owner_id: str, plan_id: str, revision: int, tracklist: Tracklist
    ) -> PlanSnapshot:
        with self.session_factory.begin() as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            plan = session.get(Plan, plan_id)
            if plan is None or plan.owner_id != owner_id:
                raise PlanNotFoundError("Plan introuvable.")
            if revision != plan.revision:
                raise RevisionConflictError(plan.revision)
            current = session.scalar(
                select(PlanSnapshot).where(
                    PlanSnapshot.plan_id == plan_id, PlanSnapshot.revision == revision
                )
            )
            if current is None:
                raise PlanUnavailableError("Aucune tracklist préparée.")
            if len(json.loads(current.tracklist_json)["tracks"]) != len(tracklist.tracks):
                raise ValueError("Le nombre de pistes ne peut pas changer.")
            plan.revision += 1
            snapshot = PlanSnapshot(
                id=f"snapshot_{uuid4().hex}",
                plan_id=plan_id,
                revision=plan.revision,
                tracklist_json=json.dumps(tracklist.asdict(), ensure_ascii=False),
                source=current.source,
                warnings_json=current.warnings_json,
            )
            session.add(snapshot)
        return snapshot

    def create_operation(
        self,
        owner_id: str,
        operation_type: str,
        plan_id: str | None = None,
        status: str = "attente",
        operation_id: str | None = None,
    ) -> Operation:
        operation = Operation(
            id=operation_id or f"operation_{uuid4().hex}",
            owner_id=owner_id,
            plan_id=plan_id,
            operation_type=operation_type,
            status=status,
        )
        with self.session_factory() as session:
            session.add(operation)
            session.commit()
            session.refresh(operation)
            return operation

    def get_operation(self, operation_id: str) -> Operation | None:
        with self.session_factory() as session:
            return session.scalar(select(Operation).where(Operation.id == operation_id))

    def list_operations(self, owner_id: str) -> list[Operation]:
        with self.session_factory() as session:
            statement = (
                select(Operation)
                .where(Operation.owner_id == owner_id)
                .order_by(Operation.created_at.desc(), Operation.id)
            )
            return list(session.scalars(statement))

    def interrupted_operations(self) -> list[Operation]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(Operation).where(
                        Operation.status.in_(("attente", "en_cours", "annulation_en_cours"))
                    )
                )
            )

    def record_publication(
        self, operation_id: str, location: str, target: Path, staged: Path
    ) -> PublicationEntry:
        entry = PublicationEntry(
            operation_id=operation_id, location=location, target=str(target), staged=str(staged)
        )
        with self.session_factory.begin() as session:
            session.add(entry)
        return entry

    def publication_entries(self, operation_id: str) -> list[PublicationEntry]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(PublicationEntry).where(PublicationEntry.operation_id == operation_id)
                )
            )

    def clear_publication(self, operation_id: str) -> None:
        with self.session_factory.begin() as session:
            for entry in session.scalars(
                select(PublicationEntry).where(PublicationEntry.operation_id == operation_id)
            ):
                session.delete(entry)

    def completed_publications(self) -> list[Operation]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(Operation)
                    .join(PublicationEntry, PublicationEntry.operation_id == Operation.id)
                    .where(Operation.status == "terminee")
                ).unique()
            )

    def pending_cleanup(self) -> list[Operation]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(Operation).where(
                        Operation.status == "echouee",
                        Operation.error_json.is_not(None),
                        Operation.error_json.contains('"NETTOYAGE_INCOMPLET"'),
                    )
                )
            )

    def update_operation(
        self,
        operation_id: str,
        *,
        status: str,
        step: str | None = None,
        error: Any | None = None,
        result: Any | None = None,
    ) -> Operation | None:
        with self.session_factory() as session:
            operation = session.get(Operation, operation_id)
            if operation is None:
                return None
            operation.status = status
            operation.step = step
            if operation.treatment_link is not None:
                treatment = session.get(Treatment, operation.treatment_link.treatment_id)
                if treatment is None:
                    raise RuntimeError("Le traitement associé à l'opération est introuvable.")
                treatment.status = status
            if error is not None:
                operation.error_json = json.dumps(error, ensure_ascii=False)
            if result is not None:
                operation.result_json = json.dumps(result, ensure_ascii=False)
            session.commit()
            session.refresh(operation)
            return operation

    def update_plan(
        self,
        plan_id: str,
        *,
        metadata: Any | None = None,
        revision: int | None = None,
    ) -> Plan | None:
        with self.session_factory() as session:
            plan = session.get(Plan, plan_id)
            if plan is None:
                return None
            if metadata is not None:
                plan.metadata_json = json.dumps(metadata, ensure_ascii=False)
            if revision is not None:
                plan.revision = revision
            session.commit()
            session.refresh(plan)
            return plan

    def start_treatment(
        self,
        owner_id: str,
        plan_id: str,
        revision: int,
        album: str,
        output_format: str,
    ) -> tuple[Treatment, Operation]:
        with self.session_factory.begin() as session:
            # Empêcher une correction concurrente entre la lecture du plan et l'acceptation.
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            plan = session.get(Plan, plan_id)
            if plan is None or plan.owner_id != owner_id:
                raise PlanNotFoundError("Plan introuvable.")
            if revision != plan.revision:
                raise RevisionConflictError(plan.revision)
            snapshot = session.scalar(
                select(PlanSnapshot).where(
                    PlanSnapshot.plan_id == plan_id, PlanSnapshot.revision == revision
                )
            )
            if snapshot is None:
                raise PlanUnavailableError("Aucune tracklist préparée.")
            frozen = {
                "plan_id": plan.id,
                "revision": plan.revision,
                "url": plan.url,
                "album": album,
                "format": output_format,
                "tracklist": json.loads(snapshot.tracklist_json),
            }
            return self._record_treatment(
                session, owner_id, plan_id, json.dumps(frozen, ensure_ascii=False)
            )

    def retry_treatment(self, owner_id: str, treatment_id: str) -> tuple[Treatment, Operation]:
        with self.session_factory.begin() as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            original = session.get(Treatment, treatment_id)
            if original is None or original.owner_id != owner_id:
                raise TreatmentNotFoundError("Traitement introuvable.")
            operation = session.scalar(
                select(Operation)
                .join(TreatmentOperation)
                .where(TreatmentOperation.treatment_id == treatment_id)
            )
            if operation is None or operation.status != "echouee":
                raise TreatmentRetryError("RELANCE_REFUSEE", "Le traitement n'est pas relançable.")
            if operation.error_json and json.loads(operation.error_json)["code"] == (
                "NETTOYAGE_INCOMPLET"
            ):
                raise TreatmentRetryError(
                    "NETTOYAGE_INCOMPLET", "Le traitement doit être nettoyé avant la relance."
                )
            return self._record_treatment(session, owner_id, original.plan_id, original.frozen_json)

    @staticmethod
    def _record_treatment(
        session: Session, owner_id: str, plan_id: str, frozen: str
    ) -> tuple[Treatment, Operation]:
        treatment = Treatment(
            id=f"trait_{uuid4().hex}",
            owner_id=owner_id,
            plan_id=plan_id,
            frozen_json=frozen,
            status="attente",
        )
        operation = Operation(
            id=f"operation_{uuid4().hex}",
            owner_id=owner_id,
            plan_id=plan_id,
            operation_type="traitement",
            status="attente",
        )
        session.add_all((treatment, operation))
        session.flush()
        operation.treatment_link = TreatmentOperation(treatment_id=treatment.id)
        return treatment, operation

    def get_treatment(self, treatment_id: str) -> Treatment | None:
        with self.session_factory() as session:
            return session.scalar(select(Treatment).where(Treatment.id == treatment_id))

    def get_treatment_result(self, owner_id: str, treatment_id: str) -> Operation | None:
        with self.session_factory() as session:
            return session.scalar(
                select(Operation)
                .join(TreatmentOperation)
                .where(
                    TreatmentOperation.treatment_id == treatment_id,
                    Operation.owner_id == owner_id,
                    Operation.status == "terminee",
                )
            )

    def treatment_results(self) -> list[Operation]:
        with self.session_factory() as session:
            statement = (
                select(Operation).join(TreatmentOperation).where(Operation.status == "terminee")
            )
            return list(session.scalars(statement))
