from __future__ import annotations

import os

from rich.console import Console
from rich.table import Table
from rich.theme import Theme

_theme = Theme(
    {
        "success": "bold green",
        "error": "bold red",
        "warn": "bold yellow",
        "info": "bold cyan",
        "muted": "dim",
        "hash": "blue",
        "added": "green",
        "removed": "red",
        "changed": "yellow",
    }
)


def _color_disabled() -> bool:
    return bool(os.environ.get("NO_COLOR")) or bool(os.environ.get("TRAK_NO_COLOR"))


console = Console(theme=_theme, no_color=_color_disabled(), highlight=False)
err_console = Console(theme=_theme, stderr=True, no_color=_color_disabled(), highlight=False)


def success(message: str) -> None:
    console.print(f"[success]✓[/success] {message}")


def error(message: str) -> None:
    err_console.print(f"[error]✗[/error] {message}")


def warn(message: str) -> None:
    console.print(f"[warn]![/warn] {message}")


def info(message: str) -> None:
    console.print(f"[info]i[/info] {message}")


def make_table(title: str | None = None, columns: list[str] | None = None) -> Table:
    table = Table(title=title, show_header=True, header_style="bold", expand=False)
    for col in columns or []:
        table.add_column(col)
    return table


def short_hash(h: str, length: int = 12) -> str:
    """Trim a long hash string for display (preserves 'sha256:' prefix if present)."""
    if not h:
        return ""
    if ":" in h:
        algo, _, rest = h.partition(":")
        return f"{algo}:{rest[:length]}…"
    return h[:length] + "…" if len(h) > length else h


def format_size(size: int) -> str:
    """Human-readable file size."""
    if size is None:
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} {unit}"
        size /= 1024
    return f"{size:.1f} PB"
