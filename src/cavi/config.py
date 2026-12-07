"""Resolve configuration independently of the caller's working directory."""
from dataclasses import dataclass
from pathlib import Path

from .schemas import InputError


@dataclass(frozen=True)
class ProjectConfig:
    root: Path
    dataset: Path
    manifests: Path
    logs: Path

    @classmethod
    def from_root(cls, root: str | Path | None = None) -> "ProjectConfig":
        base = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[2]
        if not base.is_dir():
            raise InputError(f"Project root does not exist: {base}")
        return cls(base, base / "dataset", base / "config" / "cases", base / "logs")
