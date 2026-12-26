import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import config, db, main


def _make_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_radar.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_file))
    db.initialize_db()
    return TestClient(main.app)


def test_status_endpoint_reports_counts_without_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "secret-should-not-leak")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret_should_not_leak")
    client = _make_client(tmp_path, monkeypatch)

    resp = client.get("/api/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["llm_provider"] == "groq"
    assert body["llm_configured"] is True
    assert body["github_token_configured"] is True
    assert body["tracked_count"] == len(config.STARTER_PACKAGES)
    assert "secret-should-not-leak" not in resp.text
    assert "ghp_secret_should_not_leak" not in resp.text


def test_latest_report_and_tracked_delta(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)

    assert client.get("/api/package/requests/latest").status_code == 404

    signals = [
        {"label": "Latest release", "value": "12 days ago", "effect": "lowers", "detail": "Recent."},
        {"label": "Commits in last year", "value": 42, "effect": "lowers", "detail": "Active."},
        {"label": "Open issues", "value": 10, "effect": "context", "detail": "Context."},
    ]
    with db.database() as conn:
        conn.execute(
            "INSERT INTO snapshots(package_name, repository, score, level, signals_json, checked_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("requests", "psf/requests", 12, "Few signals", json.dumps(signals), "2026-12-01T10:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO snapshots(package_name, repository, score, level, signals_json, checked_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("requests", "psf/requests", 36, "Some signals", json.dumps(signals), datetime.now(timezone.utc).isoformat()),
        )

    latest = client.get("/api/package/requests/latest")
    assert latest.status_code == 200
    data = latest.json()
    assert data["cached"] is True
    assert data["score"] == 36
    assert data["repository"] == "https://github.com/psf/requests"
    assert len(data["evidence"]) >= 5

    tracked = client.get("/api/tracked")
    assert tracked.status_code == 200
    req_row = next(row for row in tracked.json()["packages"] if row["package_name"] == "requests")
    assert req_row["score"] == 36
    assert req_row["previous_score"] == 12
    assert req_row["score_delta"] == 24
    assert "rose by 24" in req_row["alert"]


def test_delete_project_keeps_tracked_packages(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)

    resp = client.post(
        "/api/import-manifest",
        json={
            "project_name": "Demo Service",
            "filename": "requirements.txt",
            "content": "requests>=2.0\nmy-custom-pkg==1.0\n",
        },
    )
    assert resp.status_code == 200
    assert any(p["name"] == "Demo Service" for p in client.get("/api/projects").json()["projects"])

    deleted = client.delete("/api/projects/Demo%20Service")
    assert deleted.status_code == 200
    assert not any(p["name"] == "Demo Service" for p in client.get("/api/projects").json()["projects"])

    tracked_names = [row["package_name"].lower() for row in client.get("/api/tracked").json()["packages"]]
    assert "my-custom-pkg" in tracked_names
    assert client.delete("/api/projects/Demo%20Service").status_code == 404


def test_research_summary_endpoint(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    resp = client.get("/api/research/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert "historical_backfill" in data
    assert "top_pypi_cohort" in data
    assert "discussion_benchmark" in data
