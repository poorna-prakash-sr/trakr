import re
import time
from datetime import date
from pathlib import Path

import yaml


def generate_run_id(trak_dir: Path) -> str:
    """Generate a run ID in YYYY-MM-DD-NNN format, auto-incrementing."""
    today = date.today().isoformat()
    manifests_dir = trak_dir / "manifests"
    pattern = re.compile(rf"^run_{re.escape(today)}-(\d{{3}})\.yaml$")

    max_seq = 0
    if manifests_dir.exists():
        for f in manifests_dir.iterdir():
            m = pattern.match(f.name)
            if m:
                max_seq = max(max_seq, int(m.group(1)))

    return f"{today}-{max_seq + 1:03d}"


def save_manifest(manifest: dict, trak_dir: Path) -> Path:
    """Write manifest dict to .trakr/manifests/run_<id>.yaml."""
    manifests_dir = trak_dir / "manifests"
    manifests_dir.mkdir(parents=True, exist_ok=True)
    path = manifests_dir / f"run_{manifest['run_id']}.yaml"
    with open(path, "w") as f:
        yaml.dump(manifest, f, default_flow_style=False, sort_keys=False)
    return path


def load_manifest(run_id: str, trak_dir: Path) -> dict:
    """Load a manifest by run_id."""
    path = trak_dir / "manifests" / f"run_{run_id}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Manifest not found: {path}")
    with open(path) as f:
        return yaml.safe_load(f)


def get_latest_manifest(trak_dir: Path) -> dict | None:
    """Return the most recent manifest, or None if no manifests exist."""
    manifests_dir = trak_dir / "manifests"
    if not manifests_dir.exists():
        return None

    manifests = sorted(manifests_dir.glob("run_*.yaml"))
    if not manifests:
        return None

    with open(manifests[-1]) as f:
        return yaml.safe_load(f)


def list_manifests(trak_dir: Path, limit: int | None = None) -> list[dict]:
    """Return manifests (newest first), optionally limited to the N most recent."""
    manifests_dir = trak_dir / "manifests"
    if not manifests_dir.exists():
        return []

    paths = sorted(manifests_dir.glob("run_*.yaml"), reverse=True)
    if limit is not None:
        paths = paths[:limit]

    result = []
    for p in paths:
        with open(p) as f:
            result.append(yaml.safe_load(f))
    return result


def build_manifest(pipeline: str, run_id: str, artifacts: list, environment: dict) -> dict:
    """Construct a manifest dict."""
    return {
        "pipeline": pipeline,
        "run_id": run_id,
        "timestamp": int(time.time()),
        "artifacts": artifacts,
        "environment": environment,
    }


def diff_manifests(m1: dict, m2: dict) -> dict:
    """Compare two manifests and return a structured diff."""
    a1_by_name = {a["name"]: a for a in m1.get("artifacts", [])}
    a2_by_name = {a["name"]: a for a in m2.get("artifacts", [])}

    all_names = set(a1_by_name) | set(a2_by_name)

    added = []
    removed = []
    changed = []

    for name in sorted(all_names):
        if name not in a1_by_name:
            added.append(name)
        elif name not in a2_by_name:
            removed.append(name)
        else:
            diffs = {}
            for key in set(a1_by_name[name]) | set(a2_by_name[name]):
                v1 = a1_by_name[name].get(key)
                v2 = a2_by_name[name].get(key)
                if v1 != v2:
                    diffs[key] = {"old": v1, "new": v2}
            if diffs:
                changed.append({"name": name, "changes": diffs})

    env_diffs = {}
    env1 = m1.get("environment", {})
    env2 = m2.get("environment", {})
    if env1.get("python") != env2.get("python"):
        env_diffs["python"] = {"old": env1.get("python"), "new": env2.get("python")}

    pkg1 = env1.get("packages", {})
    pkg2 = env2.get("packages", {})
    pkg_changes = {}
    for pkg in sorted(set(pkg1) | set(pkg2)):
        if pkg1.get(pkg) != pkg2.get(pkg):
            pkg_changes[pkg] = {"old": pkg1.get(pkg), "new": pkg2.get(pkg)}
    if pkg_changes:
        env_diffs["packages"] = pkg_changes

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "environment": env_diffs,
    }
