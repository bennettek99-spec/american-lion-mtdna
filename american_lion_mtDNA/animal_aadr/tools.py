"""Cross-platform discovery and version capture for optional external programs."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

# Executable names tried on PATH after any configured location, per tool key.
CANONICAL_NAMES: dict[str, tuple[str, ...]] = {
    "mafft": ("mafft", "mafft.bat"),
    "iqtree": ("iqtree2", "iqtree3", "iqtree", "iqtree2.exe"),
    "beast": ("beast",),
    "raxml": ("raxml-ng",),
}

VERSION_ARGUMENTS: dict[str, list[str]] = {"mafft": ["--version"], "iqtree": ["--version"], "raxml": ["--version"]}


def _as_list(configured: str | list[str] | None) -> list[str]:
    if configured is None:
        return []
    if isinstance(configured, str):
        return [configured] if configured.strip() else []
    return [str(item) for item in configured if str(item).strip()]


def resolve_tool(key: str, configured: str | list[str] | None, search_roots: list[Path]) -> dict:
    """Find a usable executable for one tool and explain how it was chosen.

    Each configured entry is tried as an absolute path, then relative to every
    search root, then on PATH. Canonical PATH names follow, so a Windows-only
    configured path does not silently disable MAFFT or IQ-TREE on Linux/macOS.
    """
    tried: list[str] = []
    for candidate in _as_list(configured) + list(CANONICAL_NAMES.get(key, (key,))):
        path = Path(candidate)
        options = [path] if path.is_absolute() else [root / path for root in search_roots]
        for option in options:
            tried.append(str(option))
            if option.is_file():
                return {"tool": key, "configured": configured, "resolved": str(option.resolve()), "via": "path", "tried": tried}
        found = shutil.which(candidate)
        tried.append(f"PATH:{candidate}")
        if found:
            return {"tool": key, "configured": configured, "resolved": found, "via": "PATH", "tried": tried}
    return {"tool": key, "configured": configured, "resolved": None, "via": None, "tried": tried}


def tool_version(key: str, resolved: str | None) -> str:
    """Return the first informative version line an executable prints, or a status string."""
    if not resolved:
        return "not found"
    arguments = VERSION_ARGUMENTS.get(key)
    if not arguments or Path(resolved).suffix.lower() in {".bat", ".cmd"}:
        return "found (version not queried)"
    try:
        completed = subprocess.run([resolved, *arguments], text=True, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"version query failed: {exc}"
    for line in (completed.stdout + "\n" + completed.stderr).splitlines():
        line = line.strip()
        if line and not line.startswith("-"):
            return line
    return "found (no version output)"
