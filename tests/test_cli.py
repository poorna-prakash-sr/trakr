"""End-to-end CLI tests using typer.testing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from trakr.cli.commands import app

runner = CliRunner()


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch) -> Path:
    """A clean working directory with a single test artifact."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "model.pkl").write_bytes(b"initial model bytes")
    return tmp_path


def test_version_flag():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.stdout


def test_init_creates_structure(sandbox: Path):
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 0
    assert (sandbox / ".trakr").is_dir()
    assert (sandbox / ".trakr" / "config.yaml").exists()
    assert (sandbox / ".trakr" / "manifests").is_dir()
    assert (sandbox / ".trakr" / "cache").is_dir()


def test_init_fails_if_already_initialized(sandbox: Path):
    runner.invoke(app, ["init"])
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 1


def test_track_and_list(sandbox: Path):
    runner.invoke(app, ["init"])
    r1 = runner.invoke(app, ["track", "model.pkl", "--name", "model", "--type", "model"])
    assert r1.exit_code == 0

    r2 = runner.invoke(app, ["list", "--json"])
    assert r2.exit_code == 0
    payload = json.loads(r2.stdout)
    assert len(payload) == 1
    assert payload[0]["name"] == "model"
    assert payload[0]["type"] == "model"


def test_untrack_removes_artifact(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])

    r = runner.invoke(app, ["untrack", "model"])
    assert r.exit_code == 0

    payload = json.loads(runner.invoke(app, ["list", "--json"]).stdout)
    assert payload == []


def test_untrack_unknown_fails(sandbox: Path):
    runner.invoke(app, ["init"])
    r = runner.invoke(app, ["untrack", "nonexistent"])
    assert r.exit_code == 1


def test_snapshot_and_verify_clean(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])

    snap = runner.invoke(app, ["snapshot"])
    assert snap.exit_code == 0

    verify = runner.invoke(app, ["verify", "--json"])
    assert verify.exit_code == 0
    payload = json.loads(verify.stdout)
    assert payload["status"] == "ok"
    assert all(a["status"] == "verified" for a in payload["artifacts"])


def test_verify_detects_drift(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])
    runner.invoke(app, ["snapshot"])

    # Tamper
    (sandbox / "model.pkl").write_bytes(b"tampered content")

    verify = runner.invoke(app, ["verify", "--json"])
    assert verify.exit_code == 1
    payload = json.loads(verify.stdout)
    assert payload["status"] == "drift"
    assert any(a["status"] == "mismatch" for a in payload["artifacts"])


def test_history_lists_snapshots(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])
    runner.invoke(app, ["snapshot"])
    runner.invoke(app, ["snapshot"])

    r = runner.invoke(app, ["history"])
    assert r.exit_code == 0
    # Two snapshots should be listed.
    assert r.stdout.count("2026-") >= 2


def test_status_reports_clean_state(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])
    runner.invoke(app, ["snapshot"])

    r = runner.invoke(app, ["status", "--json"])
    assert r.exit_code == 0
    payload = json.loads(r.stdout)
    assert payload["drift"] == "ok"
    assert payload["tracked_artifacts"] == 1
    assert payload["latest_run_id"] is not None


def test_status_reports_drift(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])
    runner.invoke(app, ["snapshot"])
    (sandbox / "model.pkl").write_bytes(b"drift!")

    payload = json.loads(runner.invoke(app, ["status", "--json"]).stdout)
    assert payload["drift"] == "drift"
    assert "model" in payload["mismatches"]


def test_diff_between_two_runs(sandbox: Path):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["track", "model.pkl", "--name", "model"])
    snap1 = runner.invoke(app, ["snapshot"])
    (sandbox / "model.pkl").write_bytes(b"new bytes, new hash")
    snap2 = runner.invoke(app, ["snapshot"])

    # Pull run_ids from the output.
    assert snap1.exit_code == 0 and snap2.exit_code == 0

    # Both run files should exist — find them on disk.
    manifest_files = sorted((sandbox / ".trakr" / "manifests").glob("run_*.yaml"))
    assert len(manifest_files) == 2
    run1 = manifest_files[0].name.removeprefix("run_").removesuffix(".yaml")
    run2 = manifest_files[1].name.removeprefix("run_").removesuffix(".yaml")

    r = runner.invoke(app, ["diff", run1, run2])
    assert r.exit_code == 0
    assert "Changed" in r.stdout or "changed" in r.stdout


def test_commands_fail_without_init(sandbox: Path):
    r = runner.invoke(app, ["snapshot"])
    assert r.exit_code == 1


def test_trak_dir_env_var(tmp_path: Path, monkeypatch):
    custom = tmp_path / "custom_trak"
    monkeypatch.chdir(tmp_path)
    (tmp_path / "model.pkl").write_bytes(b"x")
    monkeypatch.setenv("TRAKR_DIR", str(custom))

    runner.invoke(app, ["init"])
    assert custom.is_dir()
    assert (custom / "config.yaml").exists()
