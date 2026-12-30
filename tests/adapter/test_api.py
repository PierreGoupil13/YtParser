from datetime import UTC, datetime, timedelta
from io import BytesIO
from os import getenv
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from ytparser.adapters import treatment_adapter
from ytparser.adapters.api import create_app
from ytparser.adapters.operation_control import OperationControl
from ytparser.adapters.persistence import Persistence
from ytparser.core.audio_preview import AudioPreview
from ytparser.core.auth import hash_password
from ytparser.core.download import OutputFormat
from ytparser.core.models import Track, Tracklist
from ytparser.core.planning import PreparedPlan
from ytparser.core.processing import ProcessingParams

ORIGIN_HEADERS = {"Origin": "http://testserver"}


def login(client: TestClient, identifiant: str, mot_de_passe: str):
    response = client.post(
        "/api/session",
        json={"identifiant": identifiant, "mot_de_passe": mot_de_passe},
        headers=ORIGIN_HEADERS,
    )
    if response.status_code == 200:
        csrf_cookie = "__Host-csrf" if client.base_url.scheme == "https" else "csrf"
        token = response.cookies.get(csrf_cookie)
        assert token
        client.headers["X-CSRF-Token"] = token
    return response


def wait_for_operation(client: TestClient, operation_id: str) -> dict:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(f"/api/operations/{operation_id}")
        assert response.status_code == 200
        operation = response.json()
        if operation["statut"] in {"terminee", "echouee", "annulee"}:
            return operation
        sleep(0.01)
    pytest.fail(f"L'opération {operation_id} ne s'est pas terminée.")


def test_admin_create_and_list_but_non_admin_is_403(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    admin = persistence.create_account(
        identifier="admin",
        role="admin",
        password_hash=hash_password("mot de passe administrateur"),
    )
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    app = create_app(persistence, tmp_path / "library")
    client = TestClient(app, headers=ORIGIN_HEADERS)

    login_response = login(client, "alice", "une phrase de passe valide")
    assert login_response.status_code == 200
    assert (
        client.post(
            "/api/utilisateurs",
            json={"identifiant": "bob", "mot_de_passe": "une phrase de passe suffisamment longue"},
        ).status_code
        == 403
    )

    client.delete("/api/session")
    admin_login = login(client, "admin", "mot de passe administrateur")
    assert admin_login.status_code == 200
    assert (
        client.post(
            "/api/utilisateurs",
            json={"identifiant": "bob", "mot_de_passe": "une phrase de passe suffisamment longue"},
        ).status_code
        == 201
    )
    listed = client.get("/api/utilisateurs")
    assert listed.status_code == 200
    assert "bob" in [item["identifiant"] for item in listed.json()]
    assert admin.id in [item["id"] for item in listed.json()]
    persistence.close()


def test_login_sessions_logout_and_restart(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    app = create_app(persistence)

    first = TestClient(app, headers=ORIGIN_HEADERS)
    second = TestClient(app, headers=ORIGIN_HEADERS)

    wrong_account = login(first, "unknown", "une phrase de passe valide")
    wrong_password = login(first, "alice", "mot de passe incorrect")
    assert wrong_account.status_code == wrong_password.status_code == 401
    assert wrong_account.json() == wrong_password.json()

    assert login(first, "alice", "une phrase de passe valide").status_code == 200
    assert login(second, "alice", "une phrase de passe valide").status_code == 200
    assert first.get("/api/session").status_code == 200
    assert second.get("/api/session").status_code == 200

    assert first.delete("/api/session").status_code == 200
    assert first.get("/api/session").status_code == 401
    assert second.get("/api/session").status_code == 200

    assert second.delete("/api/sessions").status_code == 200
    assert second.get("/api/session").status_code == 401

    restarted_app = create_app(persistence)
    restarted = TestClient(restarted_app)
    assert restarted.get("/api/session").status_code == 401
    persistence.close()


def test_authenticated_request_slides_session_expiry(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    app = create_app(persistence, session_ttl_hours=168)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200

    first = client.get("/api/session")
    second = client.get("/api/session")
    assert first.status_code == second.status_code == 200
    assert first.json()["expire_le"] != second.json()["expire_le"]
    persistence.close()


def test_five_login_failures_block_address(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    client = TestClient(create_app(persistence), headers=ORIGIN_HEADERS)

    for _ in range(5):
        response = client.post(
            "/api/session",
            json={"identifiant": "unknown", "mot_de_passe": "incorrect"},
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/session",
        json={"identifiant": "alice", "mot_de_passe": "une phrase de passe valide"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["delai_secondes"] > 0
    persistence.close()


def test_password_change_and_admin_reset_invalidate_sessions(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("ancien mot de passe suffisamment long"),
    )
    persistence.create_account(
        identifier="admin",
        role="admin",
        password_hash=hash_password("mot de passe administrateur"),
    )
    app = create_app(persistence)
    first = TestClient(app, headers=ORIGIN_HEADERS)
    second = TestClient(app, headers=ORIGIN_HEADERS)
    for client in (first, second):
        assert login(client, "alice", "ancien mot de passe suffisamment long").status_code == 200

    wrong = first.post(
        "/api/session/mot-de-passe",
        json={
            "ancien_mot_de_passe": "mauvais",
            "nouveau_mot_de_passe": "nouveau mot de passe suffisamment long",
        },
    )
    assert wrong.status_code == 401

    changed = first.post(
        "/api/session/mot-de-passe",
        json={
            "ancien_mot_de_passe": "ancien mot de passe suffisamment long",
            "nouveau_mot_de_passe": "nouveau mot de passe suffisamment long",
        },
    )
    assert changed.status_code == 200
    assert first.get("/api/session").status_code == 401
    assert second.get("/api/session").status_code == 401

    admin_client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(admin_client, "admin", "mot de passe administrateur").status_code == 200
    reset = admin_client.post(
        f"/api/utilisateurs/{alice.id}/reinitialisation-mot-de-passe",
        json={"nouveau_mot_de_passe": "mot de passe réinitialisé suffisamment long"},
    )
    assert reset.status_code == 200
    persistence.close()


def test_wrong_origin_and_missing_csrf_are_refused(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="admin",
        role="admin",
        password_hash=hash_password("mot de passe administrateur"),
    )
    client = TestClient(create_app(persistence), headers={"Origin": "https://wrong.example"})
    login_result = client.post(
        "/api/session",
        json={"identifiant": "admin", "mot_de_passe": "mot de passe administrateur"},
    )
    assert login_result.status_code == 403

    safe = TestClient(create_app(persistence), headers=ORIGIN_HEADERS)
    login_result = login(safe, "admin", "mot de passe administrateur")
    assert login_result.status_code == 200
    safe.headers.pop("X-CSRF-Token", None)
    assert (
        safe.post(
            "/api/utilisateurs",
            json={"identifiant": "bob", "mot_de_passe": "une phrase de passe suffisamment longue"},
        ).status_code
        == 403
    )
    persistence.close()


def test_untrusted_x_forwarded_for_is_ignored(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    client = TestClient(
        create_app(persistence, trusted_proxies=()),
        headers=ORIGIN_HEADERS,
    )

    for index in range(5):
        response = client.post(
            "/api/session",
            json={"identifiant": "unknown", "mot_de_passe": "incorrect"},
            headers={"X-Forwarded-For": f"203.0.113.{index}"},
        )
        assert response.status_code == 401

    response = client.post(
        "/api/session",
        json={"identifiant": "alice", "mot_de_passe": "une phrase de passe valide"},
        headers={"X-Forwarded-For": "203.0.113.99"},
    )
    assert response.status_code == 429
    persistence.close()


def test_https_session_is_host_only_and_logout_requires_csrf(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    password = "une phrase de passe valide"
    persistence.create_account("alice", password_hash=hash_password(password))
    client = TestClient(create_app(persistence, secure_cookies=True), base_url="https://testserver")
    origin = {"Origin": "https://testserver"}
    authentic = client.post(
        "/api/session", json={"identifiant": "alice", "mot_de_passe": password}, headers=origin
    )
    assert authentic.status_code == 200
    cookies = authentic.headers.get_list("set-cookie")
    session = next(header for header in cookies if header.startswith("__Host-session="))
    assert all(
        attribute in session for attribute in ("HttpOnly", "Secure", "SameSite=strict", "Path=/")
    )
    assert "Domain=" not in session
    csrf = authentic.cookies.get("__Host-csrf")
    assert csrf and csrf not in authentic.text
    assert client.get("/api/session").status_code == 200
    assert client.delete("/api/session", headers=origin).status_code == 403
    assert client.delete("/api/session", headers=origin | {"X-CSRF-Token": csrf}).status_code == 200
    assert client.get("/api/session").status_code == 401
    invalid = client.post(
        "/api/session",
        json={"identifiant": "alice", "mot_de_passe": {"invalid": password}},
        headers=origin,
    )
    assert invalid.status_code == 422
    assert password not in invalid.text
    persistence.close()


def test_plan_details_are_private_and_structured(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    persistence.create_account(
        identifier="bob",
        role="user",
        password_hash=hash_password("une autre phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={
            "titre": "Compilation",
            "duree_secondes": 90.0,
            "source": "chapters",
            "affinage": True,
            "avertissements": ["À vérifier"],
            "frontieres_affinees": [
                {
                    "avant_piste": 2,
                    "origine_secondes": 45.0,
                    "proposition_secondes": 45.123,
                    "methode": "silence",
                    "avertissement": "À vérifier",
                }
            ],
            "audio_ecoute": {"statut": "disponible", "expire_le": "2026-12-30T10:00:00Z"},
        },
    )
    persistence.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={
            "tracks": [
                {"number": 1, "start": 0.0, "end": 45.123, "title": "One", "artist": "A"},
                {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
            ]
        },
        source="chapters",
        warnings=["À vérifier"],
    )

    app = create_app(persistence)
    alice_client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(alice_client, "alice", "une phrase de passe valide").status_code == 200
    details = alice_client.get(f"/api/plans/{plan.id}")
    assert details.status_code == 200
    assert details.json()["source"] == "chapters"
    assert details.json()["pistes"][0]["end"] == 45.123
    assert details.json()["frontieres_affinees"][0]["proposition_secondes"] == 45.123
    assert details.json()["affinage"] is True

    bob_client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(bob_client, "bob", "une autre phrase de passe valide").status_code == 200
    assert bob_client.get(f"/api/plans/{plan.id}").status_code == 404
    persistence.close()


def test_tracklist_save_rejects_overlap_count_and_keeps_last_valid(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={"source": "chapters", "avertissements": []},
    )
    persistence.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={
            "tracks": [
                {"number": 1, "start": 0.0, "end": 45.123, "title": "One", "artist": "A"},
                {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
            ]
        },
        source="chapters",
    )
    app = create_app(persistence)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200

    overlap = client.put(
        f"/api/plans/{plan.id}/pistes",
        json={
            "revision": 1,
            "pistes": [
                {"number": 1, "start": 0.0, "end": 50.0, "title": "One", "artist": "A"},
                {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
            ],
        },
    )
    assert overlap.status_code == 422

    count_changed = client.put(
        f"/api/plans/{plan.id}/pistes",
        json={
            "revision": 1,
            "pistes": [
                {"number": 1, "start": 0.0, "end": 90.0, "title": "One", "artist": "A"},
            ],
        },
    )
    assert count_changed.status_code == 422

    valid = client.put(
        f"/api/plans/{plan.id}/pistes",
        json={
            "revision": 1,
            "pistes": [
                {"number": 1, "start": 0.0, "end": 45.123, "title": "One changed", "artist": "A"},
                {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
            ],
        },
    )
    assert valid.status_code == 200
    assert valid.json()["revision"] == 2

    snapshots = persistence.get_snapshots(plan.id)
    assert len(snapshots) == 2
    latest = snapshots[-1].tracklist_json
    assert "One changed" in latest
    assert "45.123" in latest
    persistence.close()


def test_fractional_boundary_origin_and_proposed_restoration_are_preserved(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={
            "source": "chapters",
            "avertissements": [],
            "frontieres_affinees": [
                {
                    "avant_piste": 2,
                    "origine_secondes": 45.0,
                    "proposition_secondes": 45.123,
                    "methode": "silence",
                    "avertissement": "À vérifier",
                }
            ],
        },
    )
    original_tracks = [
        {"number": 1, "start": 0.0, "end": 45.123, "title": "One", "artist": "A"},
        {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
    ]
    persistence.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={"tracks": original_tracks},
        source="chapters",
    )
    app = create_app(persistence)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200

    corrected = client.put(
        f"/api/plans/{plan.id}/pistes",
        json={
            "revision": 1,
            "pistes": [
                {"number": 1, "start": 0.0, "end": 46.5, "title": "One renamed", "artist": "A"},
                {"number": 2, "start": 46.5, "end": 90.0, "title": "Two", "artist": "B"},
            ],
        },
    )
    assert corrected.status_code == 200
    details = client.get(f"/api/plans/{plan.id}")
    assert details.status_code == 200
    assert details.json()["pistes"][0]["end"] == 46.5
    assert details.json()["pistes"][1]["start"] == 46.5
    boundary = details.json()["frontieres_affinees"][0]
    assert boundary["origine_secondes"] == 45.0
    assert boundary["proposition_secondes"] == 45.123
    assert boundary["avant_piste"] == 2

    restore_payload = {
        "revision": 2,
        "pistes": [
            {"number": 1, "start": 0.0, "end": 45.123, "title": "One renamed", "artist": "A"},
            {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
        ],
    }
    restored = client.put(f"/api/plans/{plan.id}/pistes", json=restore_payload)
    assert restored.status_code == 200
    restored_details = client.get(f"/api/plans/{plan.id}")
    assert restored_details.json()["pistes"][0]["end"] == 45.123
    assert restored_details.json()["pistes"][1]["start"] == 45.123
    persistence.close()


def test_preview_is_prepared_automatically_and_expires_in_24_hours(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    tracklist = Tracklist((Track(number=1, start=0.0, end=90.0, title="One", artist="A"),))

    def fake_preparer(_url, artist=None, refine=False):
        return PreparedPlan(
            title="Compilation",
            duration=90.0,
            source="chapters",
            tracklist=tracklist,
            original_tracklist=tracklist,
        )

    archive = tmp_path / "archive"
    archive.mkdir()

    def fake_preview(_url, target_dir: Path):
        target_dir.mkdir(parents=True, exist_ok=True)
        audio = target_dir / "audio.m4a"
        audio.write_bytes(b"audio")
        return AudioPreview(
            path=audio,
            expires_at=datetime.now(UTC).replace(microsecond=0) + timedelta(hours=24),
        )

    app = create_app(
        persistence,
        archive_root=archive,
        plan_preparer=fake_preparer,
        preview_preparer=fake_preview,
    )
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200
    accepted = client.post(
        "/api/plans",
        json={"url": "https://www.youtube.com/watch?v=abc123"},
    )
    assert accepted.status_code == 202
    assert wait_for_operation(client, accepted.json()["operation_id"])["statut"] == "terminee"
    plan = persistence.get_plan(accepted.json()["plan_id"])
    assert plan is not None
    assert '"statut": "disponible"' in plan.metadata_json
    preview = archive / "audio-preview" / plan.id / "audio.m4a"
    assert preview.read_bytes() == b"audio"
    persistence.close()


def test_expired_preview_cleanup_failure_is_reported(
    tmp_path: Path,
    monkeypatch,
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={
            "audio_ecoute": {
                "statut": "disponible",
                "expire_le": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            }
        },
    )
    archive = tmp_path / "archive"
    preview = archive / "audio-preview" / plan.id
    preview.mkdir(parents=True)
    (preview / "audio.m4a").write_bytes(b"expired")

    original_unlink = Path.unlink

    def fail_preview_unlink(path: Path, *args, **kwargs):
        if path == preview / "audio.m4a":
            raise OSError("nettoyage impossible")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_preview_unlink)
    app = create_app(persistence, archive_root=archive)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200
    expired = client.get(f"/api/plans/{plan.id}/audio")
    assert expired.status_code == 410
    updated = persistence.get_plan(plan.id)
    assert updated is not None
    assert '"statut": "echec"' in updated.metadata_json
    assert "nettoyage impossible" in updated.metadata_json
    persistence.close()


def test_expired_preview_is_410_and_plan_is_preserved(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={
            "titre": "Compilation",
            "audio_ecoute": {
                "statut": "disponible",
                "expire_le": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            },
        },
    )
    persistence.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={
            "tracks": [
                {"number": 1, "start": 0.0, "end": 90.0, "title": "Corrigée", "artist": "A"},
            ]
        },
        source="chapters",
    )
    archive = tmp_path / "archive"
    preview = archive / "audio-preview" / plan.id
    preview.mkdir(parents=True)
    (preview / "audio.m4a").write_bytes(b"expired")

    app = create_app(persistence, archive_root=archive)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200
    expired = client.get(f"/api/plans/{plan.id}/audio")
    assert expired.status_code == 410
    assert not (preview / "audio.m4a").exists()
    assert persistence.get_snapshots(plan.id)
    updated = persistence.get_plan(plan.id)
    assert updated is not None
    assert '"statut": "expire"' in updated.metadata_json
    persistence.close()


def test_preview_audio_supports_private_partial_ranges_and_404(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    persistence.create_account(
        identifier="bob",
        role="user",
        password_hash=hash_password("une autre phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={
            "audio_ecoute": {
                "statut": "disponible",
                "expire_le": (datetime.now(UTC) + timedelta(hours=24)).isoformat(),
            }
        },
    )
    archive = tmp_path / "archive"
    preview = archive / "audio-preview" / plan.id
    preview.mkdir(parents=True)
    (preview / "audio.m4a").write_bytes(b"0123456789")
    app = create_app(persistence, archive_root=archive)

    alice_client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(alice_client, "alice", "une phrase de passe valide").status_code == 200
    partial = alice_client.get(
        f"/api/plans/{plan.id}/audio",
        headers={"Range": "bytes=2-5"},
    )
    assert partial.status_code == 206
    assert partial.content == b"2345"
    assert partial.headers["Content-Range"] == "bytes 2-5/10"
    assert (
        alice_client.get(
            f"/api/plans/{plan.id}/audio",
            headers={"Range": "bytes=20-30"},
        ).status_code
        == 416
    )

    bob_client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(bob_client, "bob", "une autre phrase de passe valide").status_code == 200
    assert bob_client.get(f"/api/plans/{plan.id}/audio").status_code == 404
    persistence.close()


def test_reprepare_preview_preserves_tracklist_corrections(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={
            "source": "chapters",
            "titre": "Compilation",
            "duree_secondes": 90.0,
            "avertissements": [],
            "audio_ecoute": {"statut": "indisponible", "erreur": "audio inaccessible"},
        },
    )
    persistence.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={
            "tracks": [
                {"number": 1, "start": 0.0, "end": 90.0, "title": "Corrigée", "artist": "A"},
            ]
        },
        source="chapters",
    )
    archive = tmp_path / "archive"
    archive.mkdir()

    def fake_preview(_url, target_dir: Path):
        target_dir.mkdir(parents=True, exist_ok=True)
        audio = target_dir / "audio.m4a"
        audio.write_bytes(b"new audio")
        return AudioPreview(
            path=audio,
            expires_at=datetime.now(UTC).replace(microsecond=0) + timedelta(hours=24),
        )

    app = create_app(persistence, archive_root=archive, preview_preparer=fake_preview)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200
    reprepare = client.post(f"/api/plans/{plan.id}/audio")
    assert reprepare.status_code == 202
    operation = wait_for_operation(client, reprepare.json()["operation_id"])
    assert operation["statut"] == "terminee"

    snapshots = persistence.get_snapshots(plan.id)
    assert len(snapshots) == 1
    assert "Corrigée" in snapshots[0].tracklist_json
    updated = persistence.get_plan(plan.id)
    assert updated is not None
    assert '"statut": "disponible"' in updated.metadata_json
    assert "Corrigée" not in updated.metadata_json
    persistence.close()


def test_preview_failure_is_non_blocking_and_partial_files_are_removed(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    tracklist = Tracklist((Track(number=1, start=0.0, end=90.0, title="One", artist="A"),))

    def fake_preparer(_url, artist=None, refine=False):
        return PreparedPlan(
            title="Compilation",
            duration=90.0,
            source="chapters",
            tracklist=tracklist,
            original_tracklist=tracklist,
        )

    def failing_preview(_url, target_dir: Path):
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "partial.m4a").write_bytes(b"partial")
        raise RuntimeError("audio inaccessible")

    archive = tmp_path / "archive"
    archive.mkdir()
    app = create_app(
        persistence,
        archive_root=archive,
        plan_preparer=fake_preparer,
        preview_preparer=failing_preview,
    )
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200
    accepted = client.post(
        "/api/plans",
        json={"url": "https://www.youtube.com/watch?v=abc123"},
    )
    assert accepted.status_code == 202
    operation = wait_for_operation(client, accepted.json()["operation_id"])
    assert operation["statut"] == "terminee"
    assert operation["resultat"]["audio_ecoute"] == {
        "statut": "indisponible",
        "erreur": "La préparation de l'audio a échoué.",
    }
    plan = persistence.get_plan(accepted.json()["plan_id"])
    assert plan is not None
    assert '"statut": "indisponible"' in plan.metadata_json
    assert "La préparation de l'audio a échoué." in plan.metadata_json
    preview_dir = archive / "audio-preview" / plan.id
    assert not preview_dir.exists()
    persistence.close()


def test_stale_save_and_treatment_launch_are_conflicts(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    plan = persistence.create_plan(
        owner_id=alice.id,
        url="https://www.youtube.com/watch?v=abc123",
        metadata={"source": "chapters", "avertissements": []},
    )
    persistence.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={
            "tracks": [
                {"number": 1, "start": 0.0, "end": 45.123, "title": "One", "artist": "A"},
                {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
            ]
        },
        source="chapters",
    )
    app = create_app(persistence)
    first = TestClient(app, headers=ORIGIN_HEADERS)
    second = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(first, "alice", "une phrase de passe valide").status_code == 200
    assert login(second, "alice", "une phrase de passe valide").status_code == 200

    pistes = [
        {"number": 1, "start": 0.0, "end": 45.123, "title": "One", "artist": "A"},
        {"number": 2, "start": 45.123, "end": 90.0, "title": "Two", "artist": "B"},
    ]
    first_save = first.put(
        f"/api/plans/{plan.id}/pistes",
        json={"revision": 1, "pistes": pistes},
    )
    assert first_save.status_code == 200
    stale_save = second.put(
        f"/api/plans/{plan.id}/pistes",
        json={"revision": 1, "pistes": pistes},
    )
    assert stale_save.status_code == 409
    assert stale_save.json()["detail"]["revision_courante"] == 2

    stale_launch = second.post(
        "/api/traitements",
        json={
            "plan_id": plan.id,
            "revision": 1,
            "album": "Compilation",
            "format": "m4a",
        },
    )
    assert stale_launch.status_code == 409

    valid_launch = first.post(
        "/api/traitements",
        json={
            "plan_id": plan.id,
            "revision": 2,
            "album": "Compilation",
            "format": "m4a",
        },
    )
    assert valid_launch.status_code == 202
    accepted = valid_launch.json()
    treatment = persistence.get_treatment(accepted["traitement_id"])
    assert treatment is not None
    assert '"revision": 2' in treatment.frozen_json
    assert "45.123" in treatment.frozen_json
    operation = first.get(f"/api/operations/{accepted['operation_id']}").json()
    assert operation["traitement_id"] == treatment.id
    assert accepted["statut"] == "en_attente"
    completed = wait_for_operation(first, operation["id"])
    assert completed["erreur"]["code"] == "TRAITEMENT_NON_CONFIGURE"
    assert first.get("/api/operations").json() == [completed]
    persistence.close()


def test_async_plan_request_is_accepted_and_prepared(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    tracklist = Tracklist(
        (
            Track(number=1, start=0.0, end=45.123, title="One", artist="A"),
            Track(number=2, start=45.123, end=90.0, title="Two", artist="B"),
        )
    )

    def fake_preparer(url, artist=None, refine=False):
        assert url == "https://www.youtube.com/watch?v=abc123"
        assert artist == "A"
        assert refine is True
        return PreparedPlan(
            title="Compilation",
            duration=90.0,
            source="chapters",
            tracklist=tracklist,
            original_tracklist=tracklist,
            warnings=("À vérifier",),
        )

    app = create_app(persistence, plan_preparer=fake_preparer)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200

    accepted = client.post(
        "/api/plans",
        json={
            "url": "https://www.youtube.com/watch?v=abc123",
            "artiste_par_defaut": "A",
            "affinage": True,
        },
    )
    assert accepted.status_code == 202
    body = accepted.json()
    operation = wait_for_operation(client, body["operation_id"])
    assert operation["statut"] == "terminee"
    assert operation["plan_id"] == body["plan_id"]
    assert operation["resultat"]["plan_id"] == body["plan_id"]

    snapshots = persistence.get_snapshots(body["plan_id"])
    assert len(snapshots) == 1
    assert '"65.123"' not in snapshots[0].tracklist_json
    assert "45.123" in snapshots[0].tracklist_json
    plan = persistence.get_plan(body["plan_id"])
    assert plan is not None
    assert '"duree_secondes": 90.0' in plan.metadata_json
    persistence.close()


def test_plan_request_rejects_invalid_urls_without_operation(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )
    app = create_app(persistence)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200

    rejected = client.post(
        "/api/plans",
        json={"url": "https://evil.example/watch?v=abc"},
    )
    assert rejected.status_code == 422
    assert persistence.count_accounts() == 1
    persistence.close()


def test_plan_preparation_failure_is_structured(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(
        identifier="alice",
        role="user",
        password_hash=hash_password("une phrase de passe valide"),
    )

    def failing_preparer(*_args, **_kwargs):
        raise FileNotFoundError(tmp_path / "private.m4a")

    app = create_app(persistence, plan_preparer=failing_preparer)
    client = TestClient(app, headers=ORIGIN_HEADERS)
    assert login(client, "alice", "une phrase de passe valide").status_code == 200

    accepted = client.post(
        "/api/plans",
        json={"url": "https://www.youtube.com/watch?v=abc123"},
    )
    assert accepted.status_code == 202
    operation = wait_for_operation(client, accepted.json()["operation_id"])
    assert operation["statut"] == "echouee"
    assert operation["resultat"] is None
    assert operation["erreur"] == {
        "code": "PREPARATION_PLAN_ECHOUEE",
        "message": "La préparation du plan a échoué.",
    }
    persistence.close()


def test_preparations_are_queued_and_operation_history_is_private(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        password_hash=hash_password("une phrase de passe valide"),
    )
    admin = persistence.create_account(
        identifier="admin",
        role="admin",
        password_hash=hash_password("mot de passe administrateur"),
    )
    admin_op = persistence.create_operation(owner_id=admin.id, operation_type="preparation_plan")
    started = Event()
    release = Event()
    tracklist = Tracklist((Track(number=1, start=0, end=90, title="One", artist="A"),))

    def prepare(url: str, **_kwargs) -> PreparedPlan:
        if url.endswith("first"):
            started.set()
            if not release.wait(5):
                raise TimeoutError("La préparation d'essai n'a pas été libérée.")
        return PreparedPlan("Compilation", 90, "chapters", tracklist, tracklist)

    app = create_app(persistence, plan_preparer=prepare)
    administrator = TestClient(app, headers=ORIGIN_HEADERS)
    assert administrator.get("/api/operations").status_code == 401
    assert login(administrator, "admin", "mot de passe administrateur").status_code == 200

    with TestClient(app, headers=ORIGIN_HEADERS) as owner:
        assert login(owner, "alice", "une phrase de passe valide").status_code == 200
        try:
            first = owner.post("/api/plans", json={"url": "https://www.youtube.com/watch?v=first"})
            assert first.status_code == 202
            assert started.wait(5)
            second = owner.post(
                "/api/plans", json={"url": "https://www.youtube.com/watch?v=second"}
            )
            assert second.status_code == 202
            first_id = first.json()["operation_id"]
            second_id = second.json()["operation_id"]
            history = owner.get("/api/operations")
            assert history.status_code == 200
            queued, running = history.json()
            assert queued == {
                "id": second_id,
                "type": "preparation_plan",
                "statut": "en_attente",
                "etape": None,
                "plan_id": second.json()["plan_id"],
                "traitement_id": None,
                "resultat": None,
                "erreur": None,
                "nettoyage": None,
            }
            assert running["id"] == first_id
            assert running["statut"] == "en_cours"
            assert running["etape"] == "preparation_plan"
            assert "pourcentage" not in running
            assert administrator.get(f"/api/operations/{first_id}").status_code == 404
            assert owner.get(f"/api/operations/{admin_op.id}").status_code == 404
            assert [item["id"] for item in administrator.get("/api/operations").json()] == [
                admin_op.id
            ]
        finally:
            release.set()
        assert wait_for_operation(owner, first_id)["statut"] == "terminee"
        assert wait_for_operation(owner, second_id)["statut"] == "terminee"

    assert len(persistence.list_operations(alice.id)) == 2
    persistence.close()


def test_treatment_consumes_the_frozen_revision_and_a_separate_source(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice",
        password_hash=hash_password("une phrase de passe valide"),
    )
    persistence.create_account(
        identifier="bob", password_hash=hash_password("une autre phrase de passe valide")
    )
    url = "https://www.youtube.com/watch?v=abc123"
    track = Track(number=1, start=0.123, end=90, title="Original", artist="A")
    plan = persistence.create_plan(owner_id=alice.id, url=url)
    persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=Tracklist((track,)).asdict())
    archive = tmp_path / "archives-privees"
    library = tmp_path / "bibliotheque"
    library.mkdir()
    preview = archive / "audio-preview" / plan.id / "audio.m4a"
    preview.parent.mkdir(parents=True)
    preview.write_bytes(b"audio d'ecoute")
    started = Event()
    release = Event()

    def prepare(frozen_url: str, params: ProcessingParams, work: Path) -> tuple[Path, ...]:
        started.set()
        if not release.wait(5):
            raise TimeoutError("Le traitement d'essai n'a pas été libéré.")
        assert frozen_url == url
        assert params.album == "Compilation"
        assert params.profile.format is OutputFormat.MP3
        assert params.tracklist == Tracklist((track,))
        assert work.parent == archive / "traitements"
        assert preview.read_bytes() == b"audio d'ecoute"
        target = work / "pistes" / "A" / "Compilation" / "01 - Original.mp3"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"piste exportee")
        return (target,)

    app = create_app(persistence, library, archive_root=archive, treatment_preparer=prepare)
    another = TestClient(app, headers=ORIGIN_HEADERS)
    with TestClient(app, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        accepted = client.post(
            "/api/traitements",
            json={"plan_id": plan.id, "revision": 1, "album": "Compilation", "format": "mp3"},
        )
        assert accepted.status_code == 202
        operation_id = accepted.json()["operation_id"]
        try:
            assert started.wait(5)
            operation = client.get(f"/api/operations/{operation_id}").json()
            assert operation["statut"] == "en_cours"
            assert operation["etape"] == "preparation_pistes"
            saved = client.put(
                f"/api/plans/{plan.id}/pistes",
                json={"revision": 1, "pistes": [track.asdict() | {"title": "Corrigée"}]},
            )
            assert saved.status_code == 200
        finally:
            release.set()
        operation = wait_for_operation(client, operation_id)
        assert operation["statut"] == "terminee"
        assert operation["resultat"]["pistes"][0]["titre"] == "Original"
        late = client.post(f"/api/operations/{operation_id}/annulation")
        assert late.status_code == 409
        assert late.json()["detail"]["code"] == "ANNULATION_TROP_TARDIVE"
        treatment = f"/api/traitements/{accepted.json()['traitement_id']}"
        result = client.get(f"{treatment}/fichiers")
        assert result.status_code == 200
        assert result.json()["pistes"] == [
            {
                "numero": 1,
                "nom": "01 - Original.mp3",
                "titre": "Original",
                "artiste": "A",
                "taille_octets": len(b"piste exportee"),
            }
        ]
        assert result.json()["archive"]["statut"] == "disponible"
        assert str(library) not in result.text
        assert str(archive) not in result.text
        published = library / "alice" / "A" / "Compilation" / "01 - Original.mp3"
        published.write_bytes(b"modifiee apres publication")
        zipped = client.get(f"{treatment}/archive")
        assert zipped.status_code == 200
        assert zipped.headers["Content-Type"] == "application/zip"
        with ZipFile(BytesIO(zipped.content)) as zip_file:
            assert zip_file.namelist() == ["01 - Original.mp3"]
            assert zip_file.read("01 - Original.mp3") == b"piste exportee"
        assert another.get(f"{treatment}/archive").status_code == 401
        assert login(another, "bob", "une autre phrase de passe valide").status_code == 200
        assert another.get(f"{treatment}/fichiers").status_code == 404
        assert another.get(f"{treatment}/archive").status_code == 404
    assert preview.read_bytes() == b"audio d'ecoute"
    persistence.close()


@pytest.mark.parametrize("operation_type", ["preparation_plan", "traitement"])
def test_running_operation_is_cancelled_after_work_has_stopped(
    tmp_path: Path, operation_type: str
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice", password_hash=hash_password("une phrase de passe valide")
    )
    tracklist = Tracklist((Track(number=1, start=0, end=90, title="One", artist="A"),))
    url = "https://www.youtube.com/watch?v=abc123"
    plan = persistence.create_plan(owner_id=alice.id, url=url)
    persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=tracklist.asdict())
    archive = tmp_path / "archives-privees"
    archive.mkdir()
    library = tmp_path / "bibliotheque"
    library.mkdir()
    started = Event()
    release = Event()

    def pause() -> None:
        started.set()
        if not release.wait(5):
            raise TimeoutError("L'opération d'essai n'a pas été libérée.")

    def prepare_plan(_url, **_kwargs) -> PreparedPlan:
        pause()
        return PreparedPlan("Compilation", 90, "chapters", tracklist, tracklist)

    def prepare_treatment(_url, _params, work: Path) -> tuple[Path, ...]:
        (work / "partial").touch()
        pause()
        return ()

    app = create_app(
        persistence,
        library,
        archive_root=archive,
        plan_preparer=prepare_plan,
        treatment_preparer=prepare_treatment,
    )
    with TestClient(app, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        accepted = (
            client.post("/api/plans", json={"url": url})
            if operation_type == "preparation_plan"
            else client.post(
                "/api/traitements",
                json={"plan_id": plan.id, "revision": 1, "album": "Compilation", "format": "mp3"},
            )
        )
        assert accepted.status_code == 202
        ids = accepted.json()
        operation_url = f"/api/operations/{ids['operation_id']}"
        try:
            assert started.wait(5)
            assert client.get(operation_url).json()["statut"] == "en_cours"
            cancelled = client.post(f"{operation_url}/annulation")
            assert cancelled.status_code == 202
            assert cancelled.json()["statut"] == "annulation_en_cours"
            assert client.get(operation_url).json()["statut"] == "annulation_en_cours"
        finally:
            release.set()
        assert wait_for_operation(client, ids["operation_id"])["statut"] == "annulee"
        if operation_type == "preparation_plan":
            assert persistence.get_snapshots(ids["plan_id"]) == []
        else:
            assert not (archive / "traitements" / ids["traitement_id"]).exists()
            assert not (library / "alice").exists()
    persistence.close()


def test_publication_does_not_overwrite_and_uses_personal_libraries(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    library = tmp_path / "bibliotheque"
    library.mkdir()
    archive = tmp_path / "archives-privees"
    archive.mkdir()
    tracklist = Tracklist((Track(number=1, start=0, end=90, title="Song", artist="A"),))
    relative = Path("A") / "Compilation" / "01 - Song.m4a"
    preserved = library / "alice" / relative
    preserved.parent.mkdir(parents=True)
    preserved.write_bytes(b"fichier preexistant")

    def prepare(_url: str, _params: ProcessingParams, work: Path) -> tuple[Path, ...]:
        file = work / "pistes" / relative
        file.parent.mkdir(parents=True)
        file.write_bytes(b"nouvelle piste")
        return (file,)

    app = create_app(persistence, library, archive_root=archive, treatment_preparer=prepare)
    with TestClient(app, headers=ORIGIN_HEADERS) as client:
        for identifier in ("alice", "bob"):
            password = "une phrase de passe valide"
            account = persistence.create_account(
                identifier=identifier, password_hash=hash_password(password)
            )
            plan = persistence.create_plan(
                owner_id=account.id, url="https://www.youtube.com/watch?v=abc123"
            )
            persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=tracklist.asdict())
            assert login(client, identifier, password).status_code == 200
            accepted = client.post(
                "/api/traitements",
                json={"plan_id": plan.id, "revision": 1, "album": "Compilation", "format": "m4a"},
            )
            assert accepted.status_code == 202
            operation = wait_for_operation(client, accepted.json()["operation_id"])
            if identifier == "alice":
                assert operation["statut"] == "echouee"
                assert operation["erreur"]["code"] == "CONFLIT_PUBLICATION"
            else:
                assert operation["statut"] == "terminee"
    assert preserved.read_bytes() == b"fichier preexistant"
    assert (library / "bob" / relative).read_bytes() == b"nouvelle piste"
    persistence.close()


@pytest.mark.parametrize("failure", ["decoupe", "zip", "publication"])
def test_failed_processing_cleans_only_its_own_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    account = persistence.create_account(
        identifier="alice", password_hash=hash_password("une phrase de passe valide")
    )
    plan = persistence.create_plan(
        owner_id=account.id, url="https://www.youtube.com/watch?v=abc123"
    )
    tracks = Tracklist((Track(1, 0, 30, "One", "A"), Track(2, 30, 60, "Two", "A")))
    persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=tracks.asdict())
    archive = tmp_path / "archive"
    library = tmp_path / "library"
    paths = (Path("A") / "Compilation" / filename for filename in ("01.m4a", "02.m4a"))
    first, second = paths
    personal = library / "alice"
    foreign = personal / first.parent / "existante.m4a"
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"existante")
    preview = archive / "audio-preview" / plan.id / "audio.m4a"
    preview.parent.mkdir(parents=True)
    preview.write_bytes(b"ecoute")

    def prepare(_url: str, _params: ProcessingParams, work: Path) -> tuple[Path, ...]:
        one, two = (work / "pistes" / track for track in (first, second))
        one.parent.mkdir(parents=True)
        one.write_bytes(b"piste 1")
        if failure == "decoupe":
            raise OSError("Échec simulé de la découpe.")
        two.write_bytes(b"piste 2")
        return one, two

    if failure == "zip":

        def fail_zip(path: Path, _files: tuple[Path, ...]) -> None:
            path.write_bytes(b"zip partiel")
            raise OSError("Échec simulé de la création du ZIP.")

        monkeypatch.setattr(treatment_adapter, "_write_archive", fail_zip)
    elif failure == "publication":
        link = Path.hardlink_to

        def fail_second(destination: Path, source: Path) -> None:
            if destination == personal / second:
                assert (personal / first).is_file()
                zips = list((archive / "archives").glob("*.zip"))
                assert len(zips) == 1
                with ZipFile(zips[0]) as zipped:
                    assert zipped.read("01.m4a") == b"piste 1"
                    assert zipped.read("02.m4a") == b"piste 2"
                destination.write_bytes(b"creation externe")
            link(destination, source)

        monkeypatch.setattr(Path, "hardlink_to", fail_second)

    app = create_app(persistence, library, archive_root=archive, treatment_preparer=prepare)
    with TestClient(app, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        accepted = client.post(
            "/api/traitements",
            json={"plan_id": plan.id, "revision": 1, "album": "Compilation", "format": "m4a"},
        )
        assert accepted.status_code == 202
        ids = accepted.json()
        operation = wait_for_operation(client, ids["operation_id"])
        assert operation["statut"] == "echouee"
        expected = "CONFLIT_PUBLICATION" if failure == "publication" else "TRAITEMENT_ECHOUE"
        assert operation["erreur"]["code"] == expected

    assert not (archive / "traitements" / ids["traitement_id"]).exists()
    assert not (archive / "archives" / f"{ids['traitement_id']}.zip").exists()
    assert not (personal / f".{ids['traitement_id']}").exists()
    assert not (personal / first).exists()
    if failure == "publication":
        assert (personal / second).read_bytes() == b"creation externe"
    else:
        assert not (personal / second).exists()
    assert foreign.read_bytes() == b"existante"
    assert preview.read_bytes() == b"ecoute"
    persistence.close()


def test_interrupted_publication_recovers_without_removing_foreign_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _verify_interrupted_publication(tmp_path, tmp_path / "archive", monkeypatch)


def test_interrupted_publication_across_volumes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tempfile import TemporaryDirectory

    second_root = getenv("YTPARSER_TEST_SECOND_VOLUME")
    if not second_root:
        pytest.skip("YTPARSER_TEST_SECOND_VOLUME doit pointer vers un deuxième volume.")
    with TemporaryDirectory(prefix="ytparser-test-", dir=second_root) as staging:
        archive = Path(staging)
        assert archive.stat().st_dev != tmp_path.stat().st_dev, "Deux volumes sont requis."
        _verify_interrupted_publication(tmp_path, archive, monkeypatch)


def _verify_interrupted_publication(
    tmp_path: Path, archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "server.sqlite"
    persistence = Persistence(database)
    alice = persistence.create_account(
        identifier="alice", password_hash=hash_password("une phrase de passe valide")
    )
    plan = persistence.create_plan(owner_id=alice.id, url="https://www.youtube.com/watch?v=abc123")
    tracks = Tracklist((Track(1, 0, 30, "One", "A"), Track(2, 30, 60, "Two", "A")))
    persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=tracks.asdict())
    treatment, operation = persistence.start_treatment(alice.id, plan.id, 1, "Comp", "m4a")
    library = tmp_path / "library"
    relative = Path("A") / "Comp"
    album = library / "alice" / relative
    first, second = album / "01.m4a", album / "02.m4a"
    unrelated = album / "existant.m4a"
    album.mkdir(parents=True)
    unrelated.write_bytes("étranger".encode())

    def prepare(_url: str, _params: ProcessingParams, work: Path) -> tuple[Path, ...]:
        session = work / "pistes" / relative
        session.mkdir(parents=True)
        files = session / first.name, session / second.name
        for file in files:
            file.write_bytes(b"piste exportee")
        return files

    class Interrupted(BaseException):
        pass

    link = Path.hardlink_to

    def interrupt_after_link(destination: Path, source: Path) -> None:
        link(destination, source)
        if destination == second:
            raise Interrupted

    with monkeypatch.context() as process:
        process.setattr(Path, "hardlink_to", interrupt_after_link)
        service = treatment_adapter.TreatmentService(persistence, library, archive, prepare)
        with pytest.raises(Interrupted):
            service.execute(treatment, operation.id, OperationControl())
    assert first.read_bytes() == second.read_bytes() == b"piste exportee"
    assert (archive / "archives" / f"{treatment.id}.zip").is_file()
    assert len(persistence.publication_entries(operation.id)) == 3
    second.unlink()
    second.write_bytes(b"remplacement externe")
    persistence.close()

    restarted = Persistence(database)
    app = create_app(restarted, library, archive_root=archive)
    with TestClient(app, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        recovered = client.get(f"/api/operations/{operation.id}").json()
        assert recovered["statut"] == "echouee"
        assert recovered["erreur"]["code"] == "OPERATION_INTERROMPUE"
    assert not first.exists()
    assert second.read_bytes() == b"remplacement externe"
    assert unrelated.read_bytes() == "étranger".encode()
    assert not (archive / "archives" / f"{treatment.id}.zip").exists()
    assert not (archive / "traitements" / treatment.id).exists()
    assert not (library / "alice" / f".{treatment.id}").exists()
    assert restarted.publication_entries(operation.id) == []
    restarted.close()


def test_retry_waits_for_cleanup_and_keeps_the_original_frozen_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    alice = persistence.create_account(
        identifier="alice", password_hash=hash_password("une phrase de passe valide")
    )
    url = "https://www.youtube.com/watch?v=abc123"
    plan = persistence.create_plan(owner_id=alice.id, url=url)
    track = Track(1, 0.123, 90, "Original", "A")
    persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=Tracklist((track,)).asdict())
    library, archive = tmp_path / "library", tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    prepared: list[ProcessingParams] = []

    def prepare(frozen_url: str, params: ProcessingParams, work: Path) -> tuple[Path, ...]:
        assert frozen_url == url
        prepared.append(params)
        file = work / "pistes" / "A" / "Comp" / "01 - Original.mp3"
        file.parent.mkdir(parents=True)
        file.write_bytes(b"piste exportee")
        if len(prepared) == 1:
            raise OSError("Échec de découpe simulé.")
        return (file,)

    rmtree = treatment_adapter.shutil.rmtree

    def fail_cleanup(path: Path | str, *args, **kwargs) -> None:
        if Path(path).parent == archive / "traitements":
            raise PermissionError("Le dossier du traitement est encore utilisé.")
        rmtree(path, *args, **kwargs)

    with monkeypatch.context() as disk:
        disk.setattr(treatment_adapter.shutil, "rmtree", fail_cleanup)
        app = create_app(persistence, library, archive_root=archive, treatment_preparer=prepare)
        with TestClient(app, headers=ORIGIN_HEADERS) as client:
            assert login(client, "alice", "une phrase de passe valide").status_code == 200
            accepted = client.post(
                "/api/traitements",
                json={"plan_id": plan.id, "revision": 1, "album": "Comp", "format": "mp3"},
            )
            assert accepted.status_code == 202
            first = accepted.json()
            failed = wait_for_operation(client, first["operation_id"])
            assert failed["statut"] == "echouee"
            assert failed["nettoyage"] == "incomplet"
            assert failed["erreur"]["code"] == "NETTOYAGE_INCOMPLET"
            retry_url = f"/api/traitements/{first['traitement_id']}/relances"
            refused = client.post(retry_url)
            assert refused.status_code == 409
            assert refused.json()["detail"]["code"] == "NETTOYAGE_INCOMPLET"
            assert len(client.get("/api/operations").json()) == 1
            saved = client.put(
                f"/api/plans/{plan.id}/pistes",
                json={"revision": 1, "pistes": [track.asdict() | {"title": "Corrigée"}]},
            )
            assert saved.status_code == 200
            assert (archive / "traitements" / first["traitement_id"]).is_dir()

    restarted = create_app(persistence, library, archive_root=archive, treatment_preparer=prepare)
    with TestClient(restarted, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        assert not (archive / "traitements" / first["traitement_id"]).exists()
        failed = client.get(f"/api/operations/{first['operation_id']}").json()
        assert failed["statut"] == "echouee"
        assert failed["nettoyage"] == "termine"
        assert failed == {
            "id": first["operation_id"],
            "type": "traitement",
            "statut": "echouee",
            "etape": None,
            "plan_id": plan.id,
            "traitement_id": first["traitement_id"],
            "resultat": None,
            "erreur": {"code": "TRAITEMENT_ECHOUE", "message": "Le traitement a échoué."},
            "nettoyage": "termine",
        }
        accepted = client.post(retry_url)
        assert accepted.status_code == 202
        second = accepted.json()
        assert second["traitement_id"] != first["traitement_id"]
        assert second["operation_id"] != first["operation_id"]
        completed = wait_for_operation(client, second["operation_id"])
        assert completed["statut"] == "terminee"
        assert completed["resultat"]["pistes"][0]["titre"] == "Original"
        assert len(client.get("/api/operations").json()) == 2
    assert len(prepared) == 2
    assert prepared[0] == prepared[1]
    persistence.close()


def _seed_archive(persistence: Persistence, archive: Path, created: datetime) -> tuple[str, str]:
    alice = persistence.create_account(
        identifier="alice", password_hash=hash_password("une phrase de passe valide")
    )
    plan = persistence.create_plan(owner_id=alice.id, url="https://www.youtube.com/watch?v=abc123")
    tracks = Tracklist((Track(1, 0, 90, "One", "A"),))
    persistence.create_snapshot(plan_id=plan.id, revision=1, tracklist=tracks.asdict())
    treatment, operation = persistence.start_treatment(alice.id, plan.id, 1, "Comp", "m4a")
    path = archive / "archives" / f"{treatment.id}.zip"
    path.parent.mkdir(parents=True)
    with ZipFile(path, "w") as compressed:
        compressed.writestr("01.m4a", b"original")
    persistence.update_operation(
        operation.id,
        status="terminee",
        result={"pistes": [{"numero": 1}], "archive_creee_le": created.isoformat()},
    )
    return treatment.id, operation.id


def test_archive_reads_do_not_renew_expiry_or_remove_history(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    archive = tmp_path / "archive"
    created = datetime(2026, 12, 1, tzinfo=UTC)
    treatment_id, operation_id = _seed_archive(persistence, archive, created)
    base = f"/api/traitements/{treatment_id}"
    now = created + timedelta(days=1, hours=23)
    app = create_app(
        persistence, archive_root=archive, archive_ttl_days=2, archive_clock=lambda: now
    )
    with TestClient(app, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        assert client.get(f"{base}/archive").status_code == 200
        expiry = (created + timedelta(days=2)).isoformat()
        assert client.get(f"{base}/fichiers").json()["archive"]["expire_le"] == expiry
        now += timedelta(hours=1)
        assert client.get(f"{base}/archive").status_code == 410
        assert client.get(f"{base}/archive").status_code == 410
        result = client.get(f"{base}/fichiers").json()
        assert result["pistes"] == [{"numero": 1}]
        assert result["archive"] == {
            "statut": "expire",
            "expire_le": expiry,
            "nettoyage": "termine",
        }
        assert client.get(f"/api/operations/{operation_id}").json()["statut"] == "terminee"
    assert not (archive / "archives" / f"{treatment_id}.zip").exists()
    persistence.close()


@pytest.mark.parametrize("new_ttl", [2, 14])
def test_archive_recalculates_on_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, new_ttl: int
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    archive = tmp_path / "archive"
    created = datetime(2026, 12, 1, tzinfo=UTC)
    treatment_id, _ = _seed_archive(persistence, archive, created)
    path = archive / "archives" / f"{treatment_id}.zip"
    base = f"/api/traitements/{treatment_id}"
    now = created + timedelta(days=1)
    original = create_app(
        persistence, archive_root=archive, archive_ttl_days=7, archive_clock=lambda: now
    )
    with TestClient(original, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        assert client.get(f"{base}/archive").status_code == 200

    now += timedelta(days=7 if new_ttl == 14 else 2)
    restarted = create_app(
        persistence, archive_root=archive, archive_ttl_days=new_ttl, archive_clock=lambda: now
    )
    with TestClient(restarted, headers=ORIGIN_HEADERS) as client:
        assert path.exists() == (new_ttl == 14)
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        state = client.get(f"{base}/fichiers").json()["archive"]
        assert state["expire_le"] == (created + timedelta(days=new_ttl)).isoformat()
        assert client.get(f"{base}/archive").status_code == (200 if new_ttl == 14 else 410)
    persistence.close()


def test_failed_archive_removal_is_reported_and_never_reenables_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    archive = tmp_path / "archive"
    created = datetime(2026, 12, 1, tzinfo=UTC)
    treatment_id, _ = _seed_archive(persistence, archive, created)
    path = archive / "archives" / f"{treatment_id}.zip"
    base = f"/api/traitements/{treatment_id}"
    now = created + timedelta(days=3)
    unlink = Path.unlink

    def locked(file: Path, *args, **kwargs) -> None:
        if file == path:
            raise PermissionError("Archive verrouillée.")
        unlink(file, *args, **kwargs)

    with monkeypatch.context() as disk:
        disk.setattr(Path, "unlink", locked)
        for days in (2, 14):
            app = create_app(
                persistence,
                archive_root=archive,
                archive_ttl_days=days,
                archive_clock=lambda: now,
            )
            with TestClient(app, headers=ORIGIN_HEADERS) as client:
                assert login(client, "alice", "une phrase de passe valide").status_code == 200
                assert client.get(f"{base}/archive").status_code == 410
                state = client.get(f"{base}/fichiers").json()["archive"]
                assert state["statut"] == "expire"
                assert state["nettoyage"] == "echec"
                assert path.is_file()
    path.unlink()
    restarted = create_app(
        persistence, archive_root=archive, archive_ttl_days=14, archive_clock=lambda: now
    )
    with TestClient(restarted, headers=ORIGIN_HEADERS) as client:
        assert login(client, "alice", "une phrase de passe valide").status_code == 200
        assert client.get(f"{base}/archive").status_code == 410
        assert client.get(f"{base}/fichiers").json()["archive"]["nettoyage"] == "termine"
    persistence.close()


def _wait_for_deletion(client: TestClient, job_id: str) -> dict:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(f"/api/suppressions/{job_id}")
        assert response.status_code == 200
        if response.json()["statut"] != "en_attente":
            return response.json()
        sleep(0.01)
    pytest.fail(f"La suppression {job_id} ne s'est pas terminée.")


def test_last_administrator_cannot_self_delete_but_another_admin_can_follow(
    tmp_path: Path,
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    password = "une phrase de passe valide"
    admin = persistence.create_account("admin", "admin", hash_password(password))
    app = create_app(persistence)
    with TestClient(app, headers=ORIGIN_HEADERS) as first:
        assert login(first, "admin", password).status_code == 200
        route = f"/api/utilisateurs/{admin.id}"
        assert first.delete(route).status_code == 409
        assert first.get("/api/session").status_code == 200
        created = first.post(
            "/api/utilisateurs",
            json={"identifiant": "second", "mot_de_passe": password, "role": "admin"},
        )
        assert created.status_code == 201
        assert created.json()["role"] == "admin"
        second = TestClient(app, headers=ORIGIN_HEADERS)
        assert login(second, "second", password).status_code == 200
        accepted = first.delete(route)
        assert accepted.status_code == 202
        assert first.get("/api/session").status_code == 401
        assert login(first, "admin", password).status_code == 401
        job = _wait_for_deletion(second, accepted.json()["operation_id"])
        assert job["statut"] == "terminee"
        assert first.get(f"/api/suppressions/{job['id']}").status_code == 401
    assert persistence.get_account(admin.id) is None
    persistence.close()


@pytest.mark.parametrize("failure", [None, "cancellation", "archive"])
def test_account_deletion_preserves_published_tracks_and_confirms_only_after_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str | None
) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    archive = tmp_path / "archive"
    library = tmp_path / "library"
    password = "une phrase de passe valide"
    admin = persistence.create_account("admin", "admin", hash_password(password))
    treatment_id, finished_id = _seed_archive(persistence, archive, datetime.now(UTC))
    alice = persistence.get_account_by_identifier("alice")
    finished = persistence.get_operation(finished_id)
    assert alice is not None and finished is not None and finished.plan_id is not None
    archive_zip = archive / "archives" / f"{treatment_id}.zip"
    preview = archive / "audio-preview" / finished.plan_id / "audio.m4a"
    preview.parent.mkdir(parents=True)
    preview.write_bytes(b"audio prive")
    published = library / "alice" / "A" / "Comp" / "01.m4a"
    published.parent.mkdir(parents=True)
    published.write_bytes(b"piste publiee")
    started = Event()
    release = Event()
    rmtree = treatment_adapter.shutil.rmtree
    unlink = Path.unlink

    def fail_cleanup(path: Path | str, *args, **kwargs) -> None:
        if Path(path).parent == archive / "traitements":
            raise PermissionError("Le travail annulé est verrouillé.")
        rmtree(path, *args, **kwargs)

    def fail_archive(path: Path, *args, **kwargs) -> None:
        if path == archive_zip:
            raise PermissionError("Le ZIP est verrouillé.")
        unlink(path, *args, **kwargs)

    def prepare(_url: str, _params: ProcessingParams, work: Path) -> tuple[Path, ...]:
        (work / "partial").write_bytes(b"partiel")
        started.set()
        if not release.wait(5):
            raise TimeoutError("Le travail d'essai n'a pas été libéré.")
        return ()

    app = create_app(persistence, library, archive_root=archive, treatment_preparer=prepare)
    with TestClient(app, headers=ORIGIN_HEADERS) as administrator:
        user = TestClient(app, headers=ORIGIN_HEADERS)
        assert login(administrator, "admin", password).status_code == 200
        assert login(user, "alice", password).status_code == 200
        assert user.delete(f"/api/utilisateurs/{admin.id}").status_code == 403
        accepted = user.post(
            "/api/traitements",
            json={"plan_id": finished.plan_id, "revision": 1, "album": "Autre", "format": "m4a"},
        )
        assert accepted.status_code == 202
        running = accepted.json()
        route = f"/api/utilisateurs/{alice.id}"
        with monkeypatch.context() as disk:
            if failure == "cancellation":
                disk.setattr(treatment_adapter.shutil, "rmtree", fail_cleanup)
            elif failure == "archive":
                disk.setattr(Path, "unlink", fail_archive)
            try:
                assert started.wait(5)
                deletion = administrator.delete(route)
                assert deletion.status_code == 202
                job_id = deletion.json()["operation_id"]
                assert user.get("/api/session").status_code == 401
                private = administrator.get(f"/api/operations/{running['operation_id']}")
                assert private.status_code == 404
                assert persistence.get_account(alice.id) is not None
                pending = administrator.get(f"/api/suppressions/{job_id}")
                assert pending.json()["statut"] == "en_attente"
            finally:
                release.set()
            job = _wait_for_deletion(administrator, job_id)
            if failure is not None:
                assert job["statut"] == "echouee"
                assert job["erreur"]["code"] == "NETTOYAGE_INCOMPLET"
                assert persistence.get_account(alice.id) is not None
                assert persistence.get_plan(finished.plan_id) is not None
                assert archive_zip.is_file()
        if failure is not None:
            retry = administrator.delete(route)
            assert retry.status_code == 202
            job = _wait_for_deletion(administrator, retry.json()["operation_id"])
        assert job["statut"] == "terminee"
        assert persistence.get_account(alice.id) is None
        assert persistence.get_plan(finished.plan_id) is None
        assert persistence.list_operations(alice.id) == []
        assert persistence.get_treatment(running["traitement_id"]) is None
    assert not archive_zip.exists()
    assert not preview.exists()
    assert not (archive / "traitements" / running["traitement_id"]).exists()
    assert published.read_bytes() == b"piste publiee"
    persistence.close()


def test_guided_api_end_to_end_with_two_users(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    password = "une phrase de passe valide"
    for name in ("alice", "bob"):
        persistence.create_account(name, password_hash=hash_password(password))
    archive = tmp_path / "archive"
    archive.mkdir()
    library = tmp_path / "library"
    library.mkdir()
    track = Track(1, 0.123, 90, "Original", "A")
    tracklist = Tracklist((track,))

    def plan(_url: str, **_kwargs) -> PreparedPlan:
        return PreparedPlan("Compilation", 90, "chapters", tracklist, tracklist)

    def preview(_url: str, directory: Path) -> AudioPreview:
        audio = directory / "audio.m4a"
        audio.write_bytes(b"0123456789")
        return AudioPreview(audio, datetime.now(UTC) + timedelta(hours=24))

    def process(_url: str, params: ProcessingParams, directory: Path) -> tuple[Path, ...]:
        item = params.tracklist.tracks[0]
        assert item.start == 0.123
        path = directory / "pistes" / "A" / params.album / f"01 - {item.title}.m4a"
        path.parent.mkdir(parents=True)
        path.write_bytes(item.title.encode())
        return (path,)

    app = create_app(
        persistence,
        library,
        archive_root=archive,
        plan_preparer=plan,
        preview_preparer=preview,
        treatment_preparer=process,
    )
    with TestClient(app, headers=ORIGIN_HEADERS) as alice:
        bob = TestClient(app, headers=ORIGIN_HEADERS)
        assert login(alice, "alice", password).status_code == 200
        assert login(bob, "bob", password).status_code == 200
        for owner, other, name in ((alice, bob, "alice"), (bob, alice, "bob")):
            accepted = owner.post(
                "/api/plans", json={"url": "https://www.youtube.com/watch?v=abc123"}
            )
            assert accepted.status_code == 202
            assert (
                wait_for_operation(owner, accepted.json()["operation_id"])["statut"] == "terminee"
            )
            plan_id = accepted.json()["plan_id"]
            endpoint = f"/api/plans/{plan_id}"
            assert owner.get(endpoint).json()["pistes"] == [track.asdict()]
            assert other.get(endpoint).status_code == 404
            correction = owner.put(
                f"{endpoint}/pistes",
                json={"revision": 1, "pistes": [track.asdict() | {"title": "Corrigée"}]},
            )
            assert correction.status_code == 200
            audio = owner.get(f"{endpoint}/audio", headers={"Range": "bytes=2-5"})
            assert audio.status_code == 206 and audio.content == b"2345"
            assert other.get(f"{endpoint}/audio").status_code == 404
            treatment = owner.post(
                "/api/traitements",
                json={
                    "plan_id": plan_id,
                    "revision": correction.json()["revision"],
                    "album": "Compilation",
                    "format": "m4a",
                },
            )
            assert treatment.status_code == 202
            assert (
                wait_for_operation(owner, treatment.json()["operation_id"])["statut"] == "terminee"
            )
            private = other.get(f"/api/operations/{treatment.json()['operation_id']}")
            assert private.status_code == 404
            result = f"/api/traitements/{treatment.json()['traitement_id']}"
            assert owner.get(f"{result}/fichiers").json()["pistes"][0]["titre"] == "Corrigée"
            zipped = owner.get(f"{result}/archive")
            assert zipped.status_code == 200
            with ZipFile(BytesIO(zipped.content)) as zip_file:
                assert zip_file.read("01 - Corrigée.m4a") == "Corrigée".encode()
            assert other.get(f"{result}/archive").status_code == 404
            assert (library / name / "A" / "Compilation" / "01 - Corrigée.m4a").is_file()
    persistence.close()
