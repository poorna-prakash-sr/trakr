from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

import typer
import yaml
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn, TimeRemainingColumn, TransferSpeedColumn
from rich.tree import Tree

from trakr import __version__
from trakr.cli.output import (
    console,
    error,
    format_size,
    info,
    make_table,
    short_hash,
    success,
    warn,
)
from trakr.core.environment import capture_environment
from trakr.core.logging import configure_logging
from trakr.core.manifest import (
    build_manifest,
    diff_manifests,
    generate_run_id,
    get_latest_manifest,
    list_manifests,
    load_manifest,
    save_manifest,
)

logger = logging.getLogger("trakr")

app = typer.Typer(
    name="trakr",
    help="Trakr — Artifact integrity and drift detection for ML/data pipelines.",
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode="rich",
)

DEFAULT_TRAK_DIR = Path(".trakr")
PROGRESS_THRESHOLD = 10 * 1024 * 1024  # 10 MB


# ---------------------------------------------------------------------------
# Global callback: version, verbosity, trakr-dir resolution.
# ---------------------------------------------------------------------------


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"trakr [bold]{__version__}[/bold]")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version: bool | None = typer.Option(
        None,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Suppress informational output."),
    trak_dir: Path | None = typer.Option(
        None,
        "--trakr-dir",
        envvar="TRAKR_DIR",
        help="Path to the .trakr directory (default: ./.trakr).",
    ),
) -> None:
    """Trakr — artifact integrity for ML/data pipelines."""
    configure_logging(verbose=verbose, quiet=quiet)
    resolved = trak_dir if trak_dir is not None else DEFAULT_TRAK_DIR
    ctx.obj = {
        "trak_dir": Path(resolved),
        "quiet": quiet,
        "verbose": verbose,
    }
    logger.debug("trak_dir=%s verbose=%s quiet=%s", resolved, verbose, quiet)


# ---------------------------------------------------------------------------
# Internal helpers.
# ---------------------------------------------------------------------------


def _trak_dir(ctx: typer.Context) -> Path:
    return ctx.obj["trak_dir"]


def _is_quiet(ctx: typer.Context) -> bool:
    return bool(ctx.obj and ctx.obj.get("quiet"))


def _load_config(trak_dir: Path) -> dict:
    config_path = trak_dir / "config.yaml"
    if not config_path.exists():
        error(f"{trak_dir}/ not initialized. Run [bold]trakr init[/bold] first.")
        raise typer.Exit(1)
    with open(config_path) as f:
        return yaml.safe_load(f)


def _save_config(trak_dir: Path, config: dict) -> None:
    with open(trak_dir / "config.yaml", "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False)


def _get_handler(path: str):
    if path.startswith("s3://"):
        from trakr.handlers import s3
        return s3
    from trakr.handlers import local
    return local


def _humanize_timestamp(ts: int) -> str:
    dt = datetime.fromtimestamp(ts)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _relative_time(ts: int) -> str:
    delta = int(time.time() - ts)
    if delta < 60:
        return f"{delta}s ago"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


@app.command()
def init(ctx: typer.Context) -> None:
    """Initialize a new .trakr/ directory in the current project."""
    trak_dir = _trak_dir(ctx)

    if trak_dir.exists():
        error(f"{trak_dir}/ already exists.")
        raise typer.Exit(1)

    trak_dir.mkdir(parents=True)
    (trak_dir / "manifests").mkdir()
    (trak_dir / "cache").mkdir()

    config = {
        "pipeline": "default",
        "hash_algorithm": "sha256",
        "log_level": "info",
        "artifacts": [],
    }
    _save_config(trak_dir, config)

    success(f"Initialized [bold]{trak_dir}/[/bold]")
    if not _is_quiet(ctx):
        console.print("  [muted]- config.yaml[/muted]")
        console.print("  [muted]- manifests/[/muted]")
        console.print("  [muted]- cache/[/muted]")
        console.print(
            "\nNext: register an artifact with [bold]trakr track <path> --name <alias>[/bold]"
        )


@app.command()
def track(
    ctx: typer.Context,
    path: str = typer.Argument(..., help="Path to artifact (local file or s3://...)"),
    name: str = typer.Option(..., "--name", "-n", help="Alias for the artifact."),
    type: str | None = typer.Option(
        None, "--type", "-t", help="Artifact type (e.g. model, dataset, config)."
    ),
) -> None:
    """Register an artifact to track."""
    trak_dir = _trak_dir(ctx)
    config = _load_config(trak_dir)

    artifact = {"name": name, "path": path}
    if type:
        artifact["type"] = type

    artifacts = config.setdefault("artifacts", [])
    for i, a in enumerate(artifacts):
        if a["name"] == name:
            artifacts[i] = artifact
            _save_config(trak_dir, config)
            success(f"Updated [bold]{name}[/bold] → {path}")
            return

    artifacts.append(artifact)
    _save_config(trak_dir, config)
    success(f"Now tracking [bold]{name}[/bold] → {path}")


@app.command()
def untrack(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Name of the artifact to stop tracking."),
) -> None:
    """Remove an artifact from the tracked list."""
    trak_dir = _trak_dir(ctx)
    config = _load_config(trak_dir)

    artifacts = config.get("artifacts", [])
    for i, a in enumerate(artifacts):
        if a["name"] == name:
            removed = artifacts.pop(i)
            _save_config(trak_dir, config)
            success(f"Untracked [bold]{name}[/bold] ({removed['path']})")
            return

    error(f"No artifact named [bold]{name}[/bold] is being tracked.")
    raise typer.Exit(1)


@app.command("list")
def list_cmd(
    ctx: typer.Context,
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of a table."),
) -> None:
    """List all tracked artifacts."""
    trak_dir = _trak_dir(ctx)
    config = _load_config(trak_dir)
    artifacts = config.get("artifacts", [])
    latest = get_latest_manifest(trak_dir)
    latest_by_name = {a["name"]: a for a in (latest.get("artifacts", []) if latest else [])}

    if as_json:
        payload = []
        for a in artifacts:
            entry = dict(a)
            snap = latest_by_name.get(a["name"])
            if snap:
                for k in ("hash", "etag", "size", "last_modified"):
                    if k in snap:
                        entry[k] = snap[k]
            payload.append(entry)
        console.print_json(json.dumps(payload))
        return

    if not artifacts:
        info("No artifacts are being tracked. Use [bold]trakr track[/bold] to add one.")
        return

    table = make_table(
        title=f"Tracked artifacts ({len(artifacts)})",
        columns=["Name", "Type", "Path", "Size", "Hash/ETag"],
    )
    for a in artifacts:
        snap = latest_by_name.get(a["name"], {})
        hash_display = short_hash(snap.get("hash") or snap.get("etag") or "")
        size_display = format_size(snap.get("size")) if snap.get("size") else "-"
        table.add_row(
            f"[bold]{a['name']}[/bold]",
            a.get("type", "-"),
            a["path"],
            size_display,
            f"[hash]{hash_display}[/hash]" if hash_display else "-",
        )
    console.print(table)


@app.command()
def snapshot(ctx: typer.Context) -> None:
    """Capture a manifest of the current state of all tracked artifacts."""
    trak_dir = _trak_dir(ctx)
    config = _load_config(trak_dir)
    artifacts = config.get("artifacts", [])

    if not artifacts:
        error("No artifacts tracked. Use [bold]trakr track <path> --name <alias>[/bold] first.")
        raise typer.Exit(1)

    run_id = generate_run_id(trak_dir)
    artifact_records: list[dict] = []

    table = make_table(
        title=f"Snapshot {run_id}",
        columns=["Name", "Path", "Size", "Hash"],
    )

    for artifact in artifacts:
        handler = _get_handler(artifact["path"])
        logger.debug("Processing artifact: %s (%s)", artifact["name"], artifact["path"])
        info_dict: dict = {}

        try:
            info_dict = _collect_artifact_info(artifact, handler)
        except (FileNotFoundError, RuntimeError) as e:
            warn(f"{artifact['name']}: {e}")
            info_dict = {"error": str(e)}

        record = {"name": artifact["name"], "path": artifact["path"]}
        if artifact.get("type"):
            record["type"] = artifact["type"]
        record.update(info_dict)
        artifact_records.append(record)

        if "error" in info_dict:
            table.add_row(
                f"[error]{artifact['name']}[/error]",
                artifact["path"],
                "-",
                f"[error]{info_dict['error']}[/error]",
            )
        else:
            hash_or_etag = info_dict.get("hash") or info_dict.get("etag") or ""
            table.add_row(
                f"[bold]{artifact['name']}[/bold]",
                artifact["path"],
                format_size(info_dict.get("size", 0)),
                f"[hash]{short_hash(hash_or_etag, 16)}[/hash]",
            )

    environment = capture_environment()
    manifest = build_manifest(
        config.get("pipeline", "default"),
        run_id,
        artifact_records,
        environment,
    )
    path = save_manifest(manifest, trak_dir)

    if not _is_quiet(ctx):
        console.print(table)
    ok_count = sum(1 for r in artifact_records if "error" not in r)
    err_count = len(artifact_records) - ok_count

    summary = f"Saved [bold]{path.name}[/bold] · {ok_count} captured"
    if err_count:
        summary += f" · [error]{err_count} failed[/error]"
    success(summary)


def _collect_artifact_info(artifact: dict, handler) -> dict:
    """Collect artifact info, driving a progress bar for large local files."""
    path = artifact["path"]

    # Only the local handler supports incremental progress.
    from trakr.handlers import local as _local

    if handler is _local:
        try:
            size = os.path.getsize(path)
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Artifact not found: {path}") from exc

        if size >= PROGRESS_THRESHOLD:
            with Progress(
                TextColumn("[info]hashing[/info] {task.description}"),
                BarColumn(),
                TransferSpeedColumn(),
                TimeRemainingColumn(),
                console=console,
                transient=True,
            ) as progress:
                task_id = progress.add_task(artifact["name"], total=size)

                def _tick(n: int) -> None:
                    progress.advance(task_id, n)

                return handler.get_artifact_info(path, progress_callback=_tick)

    return handler.get_artifact_info(path)


@app.command()
def verify(
    ctx: typer.Context,
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of a table."),
) -> None:
    """Verify tracked artifacts against the latest snapshot."""
    trak_dir = _trak_dir(ctx)
    latest = get_latest_manifest(trak_dir)
    if latest is None:
        error("No manifests found. Run [bold]trakr snapshot[/bold] first.")
        raise typer.Exit(1)

    results: list[dict] = []
    all_ok = True

    for artifact in latest.get("artifacts", []):
        name = artifact["name"]

        if "error" in artifact:
            results.append({"name": name, "status": "skipped", "detail": "had error during snapshot"})
            continue

        handler = _get_handler(artifact["path"])
        try:
            current = handler.get_artifact_info(artifact["path"])
        except (FileNotFoundError, RuntimeError) as e:
            results.append({"name": name, "status": "missing", "detail": str(e)})
            all_ok = False
            continue

        if "hash" in artifact:
            if current.get("hash") == artifact["hash"]:
                results.append({"name": name, "status": "verified", "detail": "hash match"})
            else:
                results.append({"name": name, "status": "mismatch", "detail": "hash changed"})
                all_ok = False
        elif "etag" in artifact:
            if current.get("etag") == artifact["etag"]:
                results.append({"name": name, "status": "verified", "detail": "etag match"})
            else:
                results.append({"name": name, "status": "mismatch", "detail": "etag changed"})
                all_ok = False

    if as_json:
        payload = {
            "status": "ok" if all_ok else "drift",
            "run_id": latest.get("run_id"),
            "artifacts": results,
        }
        console.print_json(json.dumps(payload))
        if not all_ok:
            raise typer.Exit(1)
        return

    table = make_table(
        title=f"Verify against run_{latest.get('run_id')}",
        columns=["Artifact", "Status", "Detail"],
    )
    style_map = {
        "verified": "success",
        "mismatch": "error",
        "missing": "error",
        "skipped": "warn",
    }
    icon_map = {"verified": "✓", "mismatch": "✗", "missing": "✗", "skipped": "!"}
    for r in results:
        st = r["status"]
        table.add_row(
            f"[bold]{r['name']}[/bold]",
            f"[{style_map[st]}]{icon_map[st]} {st}[/{style_map[st]}]",
            r["detail"],
        )
    console.print(table)

    if all_ok:
        success("All artifacts verified.")
    else:
        error("Drift detected — some artifacts do not match the latest snapshot.")
        raise typer.Exit(1)


@app.command()
def diff(
    ctx: typer.Context,
    run1: str = typer.Argument(..., help="First run ID."),
    run2: str = typer.Argument(..., help="Second run ID."),
) -> None:
    """Compare two manifest snapshots."""
    trak_dir = _trak_dir(ctx)
    try:
        m1 = load_manifest(run1, trak_dir)
        m2 = load_manifest(run2, trak_dir)
    except FileNotFoundError as e:
        error(str(e))
        raise typer.Exit(1) from e

    result = diff_manifests(m1, m2)

    if not any([result["added"], result["removed"], result["changed"], result["environment"]]):
        success(f"No differences between [bold]{run1}[/bold] and [bold]{run2}[/bold].")
        return

    tree = Tree(f"[bold]Diff[/bold] {run1} [muted]→[/muted] {run2}")

    if result["added"]:
        branch = tree.add(f"[added]+ Added ({len(result['added'])})[/added]")
        for name in result["added"]:
            branch.add(f"[added]+ {name}[/added]")

    if result["removed"]:
        branch = tree.add(f"[removed]- Removed ({len(result['removed'])})[/removed]")
        for name in result["removed"]:
            branch.add(f"[removed]- {name}[/removed]")

    if result["changed"]:
        branch = tree.add(f"[changed]~ Changed ({len(result['changed'])})[/changed]")
        for item in result["changed"]:
            sub = branch.add(f"[changed]~ {item['name']}[/changed]")
            for key, vals in item["changes"].items():
                old = vals.get("old", "[muted](none)[/muted]")
                new = vals.get("new", "[muted](none)[/muted]")
                if key in ("hash", "etag"):
                    old = short_hash(str(old)) if old else old
                    new = short_hash(str(new)) if new else new
                if key == "size":
                    old = format_size(old) if isinstance(old, int) else old
                    new = format_size(new) if isinstance(new, int) else new
                sub.add(f"[muted]{key}:[/muted] {old} [muted]→[/muted] {new}")

    if result["environment"]:
        branch = tree.add("[info]Environment[/info]")
        if "python" in result["environment"]:
            p = result["environment"]["python"]
            branch.add(f"python: {p['old']} [muted]→[/muted] {p['new']}")
        if "packages" in result["environment"]:
            pkg_branch = branch.add(f"packages ({len(result['environment']['packages'])} changed)")
            for pkg, vals in sorted(result["environment"]["packages"].items()):
                old = vals.get("old") or "[muted](added)[/muted]"
                new = vals.get("new") or "[muted](removed)[/muted]"
                pkg_branch.add(f"{pkg}: {old} [muted]→[/muted] {new}")

    console.print(tree)


@app.command()
def history(
    ctx: typer.Context,
    limit: int = typer.Option(20, "--limit", "-n", help="Maximum number of snapshots to show."),
) -> None:
    """Show the snapshot history."""
    trak_dir = _trak_dir(ctx)
    manifests = list_manifests(trak_dir, limit=limit)

    if not manifests:
        info("No snapshots yet. Run [bold]trakr snapshot[/bold] to create one.")
        return

    table = make_table(
        title=f"Snapshot history ({len(manifests)})",
        columns=["Run ID", "Timestamp", "Relative", "Artifacts", "Errors"],
    )
    for m in manifests:
        arts = m.get("artifacts", [])
        err_count = sum(1 for a in arts if "error" in a)
        ts = m.get("timestamp", 0)
        err_display = (
            f"[error]{err_count}[/error]" if err_count else "[muted]0[/muted]"
        )
        table.add_row(
            f"[bold]{m.get('run_id', '?')}[/bold]",
            _humanize_timestamp(ts),
            f"[muted]{_relative_time(ts)}[/muted]",
            str(len(arts)),
            err_display,
        )
    console.print(table)


@app.command()
def status(
    ctx: typer.Context,
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of a panel."),
) -> None:
    """Show a summary of the trakr repository state."""
    trak_dir = _trak_dir(ctx)
    config = _load_config(trak_dir)
    artifacts = config.get("artifacts", [])
    latest = get_latest_manifest(trak_dir)

    mismatches: list[str] = []
    missing: list[str] = []
    if latest:
        for a in latest.get("artifacts", []):
            if "error" in a:
                continue
            handler = _get_handler(a["path"])
            try:
                current = handler.get_artifact_info(a["path"])
            except (FileNotFoundError, RuntimeError):
                missing.append(a["name"])
                continue
            expected = a.get("hash") or a.get("etag")
            got = current.get("hash") or current.get("etag")
            if expected != got:
                mismatches.append(a["name"])

    drift_status = "ok"
    if missing or mismatches:
        drift_status = "drift"

    if as_json:
        payload = {
            "pipeline": config.get("pipeline", "default"),
            "tracked_artifacts": len(artifacts),
            "latest_run_id": latest.get("run_id") if latest else None,
            "latest_timestamp": latest.get("timestamp") if latest else None,
            "drift": drift_status,
            "mismatches": mismatches,
            "missing": missing,
        }
        console.print_json(json.dumps(payload))
        return

    lines = [
        f"[info]Pipeline:[/info]          {config.get('pipeline', 'default')}",
        f"[info]Tracked artifacts:[/info] {len(artifacts)}",
    ]
    if latest:
        ts = latest.get("timestamp", 0)
        lines.append(
            f"[info]Latest snapshot:[/info]   "
            f"[bold]run_{latest['run_id']}[/bold] "
            f"[muted]({_relative_time(ts)})[/muted]"
        )
    else:
        lines.append("[info]Latest snapshot:[/info]   [muted]none yet[/muted]")

    if not latest:
        lines.append("[warn]Drift:[/warn]             [muted]unknown (no snapshot)[/muted]")
    elif drift_status == "ok":
        lines.append("[success]Drift:[/success]             [success]✓ clean[/success]")
    else:
        detail = []
        if mismatches:
            detail.append(f"{len(mismatches)} changed")
        if missing:
            detail.append(f"{len(missing)} missing")
        lines.append(f"[error]Drift:[/error]             [error]✗ {' · '.join(detail)}[/error]")

    panel = Panel(
        "\n".join(lines),
        title="[bold]trakr status[/bold]",
        border_style="info",
        padding=(1, 2),
    )
    console.print(panel)
