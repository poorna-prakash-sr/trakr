"""Tests for trakr core modules and handlers."""

import tempfile
from pathlib import Path

from trakr.cli.output import format_size, short_hash
from trakr.core.environment import capture_environment
from trakr.core.hashing import hash_file, hash_file_with_progress
from trakr.core.manifest import (
    build_manifest,
    diff_manifests,
    generate_run_id,
    get_latest_manifest,
    list_manifests,
    load_manifest,
    save_manifest,
)
from trakr.handlers.local import get_artifact_info
from trakr.handlers.s3 import parse_s3_path


def test_hash_file():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as f:
        f.write(b"hello world")
        f.flush()
        result = hash_file(f.name)

    assert result.startswith("sha256:")
    assert len(result) == 71  # "sha256:" + 64 hex chars


def test_hash_file_deterministic():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as f:
        f.write(b"deterministic content")
        f.flush()
        h1 = hash_file(f.name)
        h2 = hash_file(f.name)

    assert h1 == h2


def test_hash_file_with_progress_matches_plain():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as f:
        f.write(b"x" * (16 * 1024))  # > CHUNK_SIZE to exercise multiple callbacks
        f.flush()
        plain = hash_file(f.name)
        ticks: list[int] = []
        with_progress = hash_file_with_progress(f.name, progress_callback=ticks.append)

    assert plain == with_progress
    assert sum(ticks) == 16 * 1024
    assert len(ticks) >= 2


def test_capture_environment():
    env = capture_environment()
    assert "python" in env
    assert "packages" in env
    assert isinstance(env["packages"], dict)
    assert len(env["packages"]) > 0


def test_local_handler():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pkl") as f:
        f.write(b"model data")
        f.flush()
        info = get_artifact_info(f.name)

    assert "hash" in info
    assert "size" in info
    assert info["size"] == 10


def test_local_handler_invokes_progress_callback():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as f:
        f.write(b"abcd" * 1000)
        f.flush()
        ticks: list[int] = []
        info = get_artifact_info(f.name, progress_callback=ticks.append)

    assert info["size"] == 4000
    assert sum(ticks) == 4000


def test_parse_s3_path():
    bucket, key = parse_s3_path("s3://my-bucket/models/latest.pkl")
    assert bucket == "my-bucket"
    assert key == "models/latest.pkl"


def test_generate_run_id():
    with tempfile.TemporaryDirectory() as tmpdir:
        trak_dir = Path(tmpdir)
        (trak_dir / "manifests").mkdir()

        run_id = generate_run_id(trak_dir)
        assert run_id.endswith("-001")


def test_manifest_save_load_roundtrip():
    with tempfile.TemporaryDirectory() as tmpdir:
        trak_dir = Path(tmpdir)
        manifest = build_manifest(
            pipeline="test",
            run_id="2026-04-23-001",
            artifacts=[{"name": "model", "path": "model.pkl", "hash": "sha256:abc", "size": 100}],
            environment={"python": "3.10.0", "packages": {"numpy": "1.26.0"}},
        )

        save_manifest(manifest, trak_dir)
        loaded = load_manifest("2026-04-23-001", trak_dir)

        assert loaded["pipeline"] == "test"
        assert loaded["run_id"] == "2026-04-23-001"
        assert len(loaded["artifacts"]) == 1
        assert loaded["artifacts"][0]["name"] == "model"


def test_get_latest_manifest():
    with tempfile.TemporaryDirectory() as tmpdir:
        trak_dir = Path(tmpdir)

        assert get_latest_manifest(trak_dir) is None

        m1 = build_manifest("test", "2026-04-23-001", [], {"python": "3.10", "packages": {}})
        m2 = build_manifest("test", "2026-04-23-002", [], {"python": "3.10", "packages": {}})
        save_manifest(m1, trak_dir)
        save_manifest(m2, trak_dir)

        latest = get_latest_manifest(trak_dir)
        assert latest["run_id"] == "2026-04-23-002"


def test_list_manifests_newest_first_and_limit():
    with tempfile.TemporaryDirectory() as tmpdir:
        trak_dir = Path(tmpdir)
        (trak_dir / "manifests").mkdir()

        assert list_manifests(trak_dir) == []

        for run in ("2026-04-23-001", "2026-04-23-002", "2026-04-23-003"):
            save_manifest(
                build_manifest("test", run, [], {"python": "3.10", "packages": {}}),
                trak_dir,
            )

        all_runs = list_manifests(trak_dir)
        assert [m["run_id"] for m in all_runs] == [
            "2026-04-23-003",
            "2026-04-23-002",
            "2026-04-23-001",
        ]

        limited = list_manifests(trak_dir, limit=2)
        assert [m["run_id"] for m in limited] == ["2026-04-23-003", "2026-04-23-002"]


def test_diff_manifests_no_changes():
    m = build_manifest("test", "001", [{"name": "a", "hash": "x"}], {"python": "3.10", "packages": {}})
    result = diff_manifests(m, m)
    assert result["added"] == []
    assert result["removed"] == []
    assert result["changed"] == []


def test_diff_manifests_changes():
    m1 = build_manifest(
        "test", "001",
        [{"name": "model", "hash": "sha256:aaa", "size": 100}],
        {"python": "3.10.0", "packages": {"numpy": "1.26.0"}},
    )
    m2 = build_manifest(
        "test", "002",
        [{"name": "model", "hash": "sha256:bbb", "size": 200}, {"name": "new_artifact", "hash": "sha256:ccc"}],
        {"python": "3.11.0", "packages": {"numpy": "1.26.0", "pandas": "2.0.0"}},
    )

    result = diff_manifests(m1, m2)
    assert "new_artifact" in result["added"]
    assert len(result["changed"]) == 1
    assert result["changed"][0]["name"] == "model"
    assert result["environment"]["python"]["old"] == "3.10.0"
    assert result["environment"]["python"]["new"] == "3.11.0"
    assert "pandas" in result["environment"]["packages"]


def test_short_hash_formats_sha256_prefix():
    full = "sha256:" + "a" * 64
    out = short_hash(full, length=8)
    assert out.startswith("sha256:aaaaaaaa")
    assert out.endswith("…")


def test_short_hash_empty():
    assert short_hash("") == ""


def test_format_size_units():
    assert format_size(0) == "0 B"
    assert format_size(512) == "512 B"
    assert format_size(2048).endswith("KB")
    assert format_size(5 * 1024 * 1024).endswith("MB")
