from __future__ import annotations

import json


def login(client, username="admin", password="change-me"):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def test_update_status_requires_admin(client):
    anon = client.get("/api/hr/update/status")
    assert anon.status_code == 401
    login(client, "personal")
    assert client.get("/api/hr/update/status").status_code == 403
    assert client.post("/api/hr/update/check").status_code == 403
    assert client.post("/api/hr/update/apply").status_code == 403


def test_update_status_reports_installed_version(client):
    from app.routers.health import APP_VERSION

    login(client)
    res = client.get("/api/hr/update/status")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["installed"]["version"] == APP_VERSION
    assert body["supported"] is False
    assert body["unsupported_reason"]
    assert body["source"]["branch"] == "main"
    assert "github.com" in body["source"]["url"]


def test_update_supported_with_server_layout(tmp_path, monkeypatch):
    import app.update_service as svc
    from app.config import get_config

    cfg = get_config()
    root = tmp_path / "app"
    (root / "deploy").mkdir(parents=True)
    (root / "deploy" / "update.sh").touch()
    unit = tmp_path / "zeiterfassung-update.path"
    unit.touch()
    monkeypatch.setattr(svc, "app_root", lambda: root)
    monkeypatch.setattr(svc, "UPDATE_UNIT_PATH", unit)
    monkeypatch.setattr(svc, "UPDATE_REQUEST_DIR", svc.data_dir(cfg))
    assert svc.update_supported(cfg) == (True, None)

    other = tmp_path / "elsewhere"
    other.mkdir()
    monkeypatch.setattr(svc, "UPDATE_REQUEST_DIR", other)
    supported, reason = svc.update_supported(cfg)
    assert supported is False
    assert "Server" in (reason or "")


def test_status_write_creates_missing_directory(tmp_path, monkeypatch):
    import app.update_service as svc

    monkeypatch.setattr(svc, "data_dir", lambda cfg=None: tmp_path / "neu" / "daten")
    written = svc.write_status_file({"last_check": "x"})
    assert written["last_check"] == "x"
    assert (tmp_path / "neu" / "daten" / "update-status.json").is_file()


def test_update_check_stores_remote_state(client, monkeypatch):
    import app.update_service as svc

    login(client)

    head = {
        "sha": "feedface" * 5,
        "html_url": "https://github.com/x/y/commit/feedface",
        "commit": {"message": "Neu: Update-Knopf\n\nDetails", "committer": {"date": "2026-11-10T10:00:00Z"}},
    }
    compare = {"status": "ahead", "behind_by": 0, "ahead_by": 3}

    def fake_fetch(url, cfg):
        if url.endswith("/commits/main"):
            return head
        assert "/compare/" in url
        return compare

    monkeypatch.setattr(svc, "fetch_json", fake_fetch)
    monkeypatch.setattr(svc, "local_install_info", lambda: {"version": "0.1.0", "commit": "a" * 40})

    res = client.post("/api/hr/update/check")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["remote"]["commit"] == head["sha"]
    assert body["remote"]["message"] == "Neu: Update-Knopf"
    assert body["comparison"] == "behind"
    assert body["behind_by"] == 3
    assert body["last_check"]

    cached = client.get("/api/hr/update/status").json()
    assert cached["remote"]["commit"] == head["sha"]
    assert cached["comparison"] == "behind"


def _status_after_update(client, monkeypatch, tmp_path, *, installed: str, finished_at: str) -> dict:
    import app.update_service as svc

    login(client)
    monkeypatch.setattr(svc, "data_dir", lambda cfg=None: tmp_path)
    monkeypatch.setattr(svc, "local_install_info", lambda: {"version": "0.1.0", "commit": installed})
    svc.write_status_file(
        {
            "remote": {"commit": "b" * 40, "commit_short": "b" * 7},
            "comparison": "behind",
            "behind_by": 1,
            "last_check": "2026-12-22T18:00:00+00:00",
            "update": {"state": "done", "finished_at": finished_at},
        }
    )
    return client.get("/api/hr/update/status").json()


def test_update_status_is_current_after_update(client, monkeypatch, tmp_path):
    body = _status_after_update(
        client, monkeypatch, tmp_path, installed="b" * 40, finished_at="2026-12-22T18:05:00.123456+00:00"
    )
    assert body["comparison"] == "current"
    assert body["behind_by"] == 0


def test_update_status_drops_check_older_than_update(client, monkeypatch, tmp_path):
    # Zwischen Prüfen und Installieren kam ein weiterer Commit dazu.
    body = _status_after_update(
        client, monkeypatch, tmp_path, installed="c" * 40, finished_at="2026-12-22T18:05:00.123456+00:00"
    )
    assert body["comparison"] == "unknown"
    assert body["remote"] is None
    assert body["behind_by"] is None


def test_update_status_keeps_check_newer_than_update(client, monkeypatch, tmp_path):
    body = _status_after_update(
        client, monkeypatch, tmp_path, installed="a" * 40, finished_at="2026-12-22T17:00:00.123456+00:00"
    )
    assert body["comparison"] == "behind"
    assert body["behind_by"] == 1


def test_update_check_reads_github_direction(client, monkeypatch):
    import app.update_service as svc

    login(client)
    head = {
        "sha": "c" * 40,
        "html_url": "https://github.com/x/y/commit/c",
        "commit": {"message": "Alt", "committer": {"date": "2026-11-01T10:00:00Z"}},
    }
    answers = {
        "behind": {"status": "behind", "behind_by": 2, "ahead_by": 0},
        "diverged": {"status": "diverged", "behind_by": 1, "ahead_by": 4},
    }
    seen = {"which": "behind"}

    def fake_fetch(url, cfg):
        if "/compare/" in url:
            return answers[seen["which"]]
        return head

    monkeypatch.setattr(svc, "fetch_json", fake_fetch)
    monkeypatch.setattr(svc, "local_install_info", lambda: {"version": "0.1.0", "commit": "d" * 40})

    older = client.post("/api/hr/update/check").json()
    assert older["comparison"] == "ahead"
    assert older["behind_by"] == 0

    seen["which"] = "diverged"
    split = client.post("/api/hr/update/check").json()
    assert split["comparison"] == "diverged"
    assert split["behind_by"] == 4


def test_update_check_without_local_commit_is_unknown(client, monkeypatch):
    import app.update_service as svc

    login(client)
    head = {
        "sha": "b" * 40,
        "html_url": "https://github.com/x/y/commit/b",
        "commit": {"message": "Irgendwas", "committer": {"date": "2026-11-10T10:00:00Z"}},
    }
    calls = []

    def fake_fetch(url, cfg):
        calls.append(url)
        return head

    monkeypatch.setattr(svc, "fetch_json", fake_fetch)
    monkeypatch.setattr(svc, "local_install_info", lambda: {"version": "0.1.0", "commit": None})

    body = client.post("/api/hr/update/check").json()
    assert body["comparison"] == "unknown"
    assert body["remote"]["commit"] == "b" * 40
    assert len(calls) == 1


def test_update_check_github_failure_is_502(client, monkeypatch):
    import app.update_service as svc

    login(client)

    def boom(url, cfg):
        raise svc.UpdateCheckError("GitHub ist nicht erreichbar. Netzwerk prüfen.")

    monkeypatch.setattr(svc, "fetch_json", boom)
    res = client.post("/api/hr/update/check")
    assert res.status_code == 502
    assert "GitHub" in res.json()["detail"]


def test_update_apply_blocked_without_server_layout(client):
    login(client)
    res = client.post("/api/hr/update/apply")
    assert res.status_code == 409
    assert "Server" in res.json()["detail"]


def test_update_apply_writes_request_and_guards_rerun(client, monkeypatch):
    import app.update_service as svc
    from app.config import get_config

    login(client)
    monkeypatch.setattr(svc, "update_supported", lambda cfg: (True, None))
    monkeypatch.setattr(svc, "local_install_info", lambda: {"version": "0.1.0", "commit": "c" * 40})

    res = client.post("/api/hr/update/apply")
    assert res.status_code == 202, res.text
    assert res.json()["update"]["state"] == "running"

    data_dir = svc.data_dir(get_config())
    request_file = data_dir / "update.request"
    assert request_file.is_file()
    payload = json.loads(request_file.read_text(encoding="utf-8"))
    assert payload["requested_by"] == "admin"

    again = client.post("/api/hr/update/apply")
    assert again.status_code == 409

    request_file.unlink()
    (data_dir / "update-status.json").unlink(missing_ok=True)
