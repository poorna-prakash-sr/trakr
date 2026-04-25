# Changelog

All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

While we're on `0.x`, treat the CLI surface as unstable — flag names and
manifest fields can still change between minor versions. Once we hit `1.0.0`
this becomes a real promise.

## [0.1.0] - 2026-04-25

First public release. The MVP is end-to-end usable: register artifacts,
snapshot them, verify, diff between runs, fail CI when something drifts.

### Commands

- `trakr init` — scaffold `.trakr/` (config + manifests + cache).
- `trakr track <path> --name <alias> [--type <type>]` — register an artifact.
  Local files and `s3://...` paths both work.
- `trakr untrack <name>` — stop tracking an artifact (config-only, doesn't
  touch disk or old manifests).
- `trakr list [--json]` — show what's currently tracked, with last-known
  hashes from the latest snapshot.
- `trakr snapshot` — write a manifest with hashes, sizes, env, and an
  auto-incrementing run id (`YYYY-MM-DD-NNN`). Local files use SHA-256;
  S3 objects use ETag + size.
- `trakr verify [--json]` — re-hash and compare against the latest manifest.
  Exits 1 on drift.
- `trakr diff <run1> <run2>` — tree view of artifact and environment changes
  between two snapshots.
- `trakr history [--limit N]` — recent snapshots, newest first.
- `trakr status [--json]` — single-panel summary: tracked count, latest run,
  drift state.

### CLI

- Global flags: `--version`, `--verbose`/`-v`, `--quiet`/`-q`, `--trakr-dir`.
- `--json` output on `verify`, `list`, and `status` for CI/automation.
- Rich terminal rendering — tables, tree diffs, status panel, transient
  progress bar for files >10 MB.
- Environment variable overrides: `TRAKR_DIR`, `TRAKR_LOG_LEVEL`,
  `TRAKR_NO_COLOR` (and standard `NO_COLOR`).

### Internals

- Captures Python version and every installed package on `snapshot`.
- Modular handlers: `src/trakr/handlers/local.py` and `src/trakr/handlers/s3.py`.
  Adding a new artifact source is a single-file change.
- 30 tests (core + CLI), `ruff` clean.

### Packaging

- Distributed on PyPI as `trakr`. Optional `[s3]` extra pulls in `boto3`.
- `[dev]` extra: pytest, ruff, build.
- MIT licensed.
- Pre-commit hook shipped at `.pre-commit-hooks.yaml` so consumer repos can
  pin trakr as a hook.
- GitHub Actions: CI on Python 3.10–3.12, PyPI release workflow on tag push
  using OIDC trusted publishing.

[Unreleased]: https://github.com/your-org/trakr/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/your-org/trakr/releases/tag/v0.1.0
