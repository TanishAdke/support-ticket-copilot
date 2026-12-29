"""Tests for M6 single-server static UI serving and deployment metadata."""

from pathlib import Path

from fastapi.testclient import TestClient

import copilot.app as app_module
from copilot.config import REPO_ROOT


def test_serves_built_ui_at_root_and_keeps_api_health_working(
    tmp_path: Path, monkeypatch
) -> None:
    fake_dist = tmp_path / "web" / "dist"
    fake_assets = fake_dist / "assets"
    fake_assets.mkdir(parents=True)
    (fake_dist / "index.html").write_text(
        "<!doctype html><html><title>Support-Ticket AI Copilot</title></html>",
        encoding="utf-8",
    )
    (fake_assets / "bundle.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setattr(app_module, "REPO_ROOT", tmp_path)
    client = TestClient(app_module.create_app())

    root = client.get("/")
    assert root.status_code == 200
    assert "text/html" in root.headers["content-type"]
    assert "Support-Ticket AI Copilot" in root.text

    asset = client.get("/assets/bundle.js")
    assert asset.status_code == 200
    assert "console.log('ok');" in asset.text

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    meta = client.get("/api/meta")
    assert meta.status_code == 200
    assert meta.json()["milestone"] == "M6-deploy-ready"


def test_deploy_manifests_exist() -> None:
    assert (REPO_ROOT / "Dockerfile").is_file()
    assert (REPO_ROOT / "render.yaml").is_file()
    dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "frontend-builder" in dockerfile_text
    assert "/web/dist" in dockerfile_text
    assert "--app-dir src" in dockerfile_text
    assert "PYTHONPATH=/app/src" in dockerfile_text
