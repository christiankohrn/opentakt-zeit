from __future__ import annotations

from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import mount_frontend


@pytest.fixture
def frontend(tmp_path):
    """Kleiner Frontend-Build, daneben eine Datei, die nie herausgehen darf."""
    dist = tmp_path / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("INDEX", encoding="utf-8")
    (dist / "robots.txt").write_text("ROBOTS", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("ASSET", encoding="utf-8")
    secret = tmp_path / "config.toml"
    secret.write_text("GEHEIM", encoding="utf-8")
    app = FastAPI()
    mount_frontend(app, dist)
    with TestClient(app) as client:
        yield client, secret


def _get(client: TestClient, raw_path: str):
    # Volle URL, sonst liest der Client "//x" als Hostnamen.
    return client.get(f"http://testserver{raw_path}")


def test_frontend_files_are_served(frontend):
    client, _ = frontend
    assert _get(client, "/").text == "INDEX"
    assert _get(client, "/dienstplan/heute").text == "INDEX"
    assert _get(client, "/robots.txt").text == "ROBOTS"
    assert _get(client, "/assets/app.js").text == "ASSET"
    assert _get(client, "/api/gibt-es-nicht").status_code == 404


def test_absolute_path_stays_inside_frontend(frontend):
    client, secret = frontend
    # Ohne Laufwerk, damit der Pfad auch unter Windows absolut ist.
    absolute = secret.as_posix()[len(secret.drive):]
    for raw in (f"/{absolute}", "/" + quote(absolute, safe=""), "/%2F" + absolute.lstrip("/")):
        assert _get(client, raw).text == "INDEX", raw


def test_parent_path_stays_inside_frontend(frontend):
    client, _ = frontend
    for raw in ("/%2e%2e/%2e%2e/config.toml", "/..%2f..%2fconfig.toml", "/assets/..%2f..%2f..%2fconfig.toml"):
        assert "GEHEIM" not in _get(client, raw).text, raw


def test_unusable_path_falls_back_to_index(frontend):
    client, _ = frontend
    assert _get(client, "/%00").text == "INDEX"
    assert _get(client, "/" + "a" * 5000).text == "INDEX"
