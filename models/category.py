"""Category (list) entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config import settings
from utils.exceptions import ValidationError
from utils.helpers import as_bool, is_hex_color, new_id, now_iso


@dataclass
class Category:
    """A user-visible list such as Personal, Work or Grocery."""

    id: str
    name: str
    color: str = "#0084FF"
    is_default: bool = False
    created_at: str = field(default_factory=now_iso)

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        if not self.name:
            raise ValidationError("A list needs a name.")
        if len(self.name) > settings.MAX_CATEGORY_NAME_LENGTH:
            raise ValidationError(
                f"List names must be {settings.MAX_CATEGORY_NAME_LENGTH} characters or fewer."
            )
        if not is_hex_color(self.color):
            self.color = settings.CATEGORY_COLORS[0]
        if not self.id:
            self.id = new_id("cat")
        self.is_default = as_bool(self.is_default)
        if not self.created_at:
            self.created_at = now_iso()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation."""

        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "is_default": self.is_default,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Category":
        """Rebuild a category from stored data."""

        if not isinstance(data, dict):
            raise ValidationError("A list record must be an object.")
        name = data.get("name")
        if not isinstance(name, str):
            raise ValidationError("A list record is missing its name.")
        return cls(
            id=str(data.get("id") or new_id("cat")),
            name=name,
            color=str(data.get("color") or settings.CATEGORY_COLORS[0]),
            is_default=as_bool(data.get("is_default")),
            created_at=str(data.get("created_at") or now_iso()),
        )
