# Contributing to trakr

Thanks for your interest in contributing! trakr is intentionally small and
focused, and we aim to keep it that way. This guide should help you get
your first PR merged quickly.

## Ways to contribute

- **Report bugs** via [GitHub Issues](https://github.com/your-org/trakr/issues) — use the Bug Report template.
- **Suggest features** via the Feature Request template. Check the roadmap in the README first.
- **Write code** — good first issues are tagged `good first issue`.
- **Improve docs** — README fixes, typos, clearer examples are always welcome.

## Development setup

```bash
# 1. Fork and clone
git clone https://github.com/<your-username>/trakr.git
cd trakr

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate

# 3. Install in editable mode with dev extras
pip install -e ".[dev,s3]"

# 4. Run the tests
pytest -v

# 5. Run the linter
ruff check src/ tests/
```

## Making a change

1. Create a branch: `git checkout -b feat/my-feature` (or `fix/...`, `docs/...`).
2. Make your change, keeping it focused. Small PRs merge faster.
3. Add or update tests under `tests/`.
4. Ensure `pytest` and `ruff check` both pass locally.
5. Update `CHANGELOG.md` under `## [Unreleased]` if the change is user-visible.
6. Push and open a PR using the PR template.

## Coding style

- Python 3.10+ syntax is fine (e.g. `X | None` unions, `match`).
- We use **ruff** for linting + formatting. Config is in `pyproject.toml`.
- Keep functions small and side-effect-light. The `core/` layer should not import from `cli/`.
- Prefer descriptive names over comments. Add a comment only when the *why* is non-obvious.

## Architecture (brief)

```
src/trakr/
  cli/        # User-facing: typer commands, rich output
  core/       # Pure logic: hashing, manifest, environment, logging
  handlers/   # Artifact sources: local filesystem, S3
```

A new handler only needs to expose `get_artifact_info(path) -> dict`. Keep
network and filesystem logic inside handlers so the core stays testable.

## Versioning

trakr follows [Semantic Versioning](https://semver.org/). Bump the version in
`pyproject.toml` and `src/trakr/__init__.py` in the release PR.

## Code of conduct

This project adheres to the [Contributor Covenant](CODE_OF_CONDUCT.md). By
participating, you are expected to uphold this code.

## Questions?

Open a [Discussion](https://github.com/your-org/trakr/discussions) or tag a
maintainer on an issue. We're friendly.
