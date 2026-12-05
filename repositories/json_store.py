"""Low-level JSON document storage.

This is the only module in the project that touches the file system.  It
provides safe reads (with corruption quarantine and backup recovery) and
atomic writes (temporary file + ``os.replace``) so a crash can never leave a
half-written data file behind.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from utils.exceptions import StorageError


class JsonStore:
    """Read and write a single JSON object stored on disk."""

    def __init__(self, path: Path, backup_path: Path | None = None) -> None:
        self.path = Path(path)
        self.backup_path = (
            Path(backup_path)
            if backup_path is not None
            else self.path.with_name(self.path.name + ".bak")
        )
        self.warnings: list[str] = []

    # ------------------------------------------------------------------ #
    # Reading
    # ------------------------------------------------------------------ #

    def exists(self) -> bool:
        """Return ``True`` when the primary data file exists."""

        return self.path.exists()

    def modified_at(self) -> float | None:
        """Return the file's modification timestamp, if it exists."""

        try:
            return self.path.stat().st_mtime
        except OSError:
            return None

    def read(self) -> dict[str, Any]:
        """Load the document.

        Missing files yield ``{}``.  Unreadable or malformed files are moved
        aside and, when possible, the previous backup is restored.
        """

        self.warnings = []
        if not self.path.exists():
            backup = self._read_document(self.backup_path, quiet=True)
            if backup is not None:
                self.warnings.append(
                    "The main data file was missing, so the backup was restored."
                )
                return backup
            return {}

        try:
            return self._read_document(self.path)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError, ValueError) as exc:
            self.warnings.append(
                f"The data file could not be read ({exc}). It was moved aside."
            )
            self._quarantine()
            backup = self._read_document(self.backup_path, quiet=True)
            if backup is not None:
                self.warnings.append("Your last backup was restored instead.")
                return backup
            self.warnings.append("Starting with an empty workspace.")
            return {}

    def _read_document(self, path: Path, quiet: bool = False) -> dict[str, Any] | None:
        """Parse ``path`` and require a JSON object at the root."""

        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            if not quiet:
                raise
            self.warnings.append(f"The backup file is unreadable: {exc}")
            return None
        if not isinstance(data, dict):
            if quiet:
                self.warnings.append("The backup file does not contain a JSON object.")
                return None
            raise ValueError("The document root must be a JSON object.")
        return data

    def _quarantine(self) -> Path | None:
        """Rename a corrupt data file so the user can inspect it later."""

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.path.with_name(f"{self.path.stem}.corrupt.{stamp}{self.path.suffix}")
        try:
            self.path.replace(target)
        except OSError as exc:
            self.warnings.append(f"The damaged file could not be moved aside: {exc}")
            return None
        self.warnings.append(f"The damaged file was saved as {target.name}.")
        return target

    # ------------------------------------------------------------------ #
    # Writing
    # ------------------------------------------------------------------ #

    def write(self, data: dict[str, Any]) -> None:
        """Persist ``data`` atomically, keeping one rolling backup."""

        if not isinstance(data, dict):
            raise StorageError("Only a JSON object can be saved.")

        temporary = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                try:
                    shutil.copy2(self.path, self.backup_path)
                except OSError as exc:
                    self.warnings.append(f"A backup could not be created: {exc}")
            with temporary.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except (OSError, TypeError, ValueError) as exc:
            try:
                if temporary.exists():
                    temporary.unlink()
            except OSError:
                pass
            raise StorageError(f"Your data could not be saved: {exc}") from exc
