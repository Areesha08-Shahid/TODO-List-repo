"""List (category) business logic."""

from __future__ import annotations

from config import settings
from models.category import Category
from repositories.category_repository import CategoryRepository
from services.task_manager import TaskManager
from utils.exceptions import (
    CategoryInUseError,
    DuplicateCategoryError,
    ValidationError,
)
from utils.helpers import is_hex_color, new_id, now_iso


class CategoryManager:
    """Own the list collection, seed defaults and protect list integrity."""

    def __init__(
        self,
        repository: CategoryRepository,
        task_manager: TaskManager,
    ) -> None:
        self._repository = repository
        self._task_manager = task_manager
        self._categories: list[Category] = []
        self.warnings: list[str] = []
        self.load()

    # ------------------------------------------------------------------ #
    # Loading and persistence
    # ------------------------------------------------------------------ #

    def load(self) -> None:
        """Load lists, creating the three defaults on first run."""

        self._categories = self._repository.load()
        self.warnings = list(getattr(self._repository, "warnings", []))
        if not self._categories:
            self._seed_defaults()

    def _seed_defaults(self) -> None:
        """Create Personal, Work and Grocery for a brand-new workspace."""

        self._categories = [
            Category(
                id=entry["id"],
                name=entry["name"],
                color=entry["color"],
                is_default=True,
                created_at=now_iso(),
            )
            for entry in settings.DEFAULT_CATEGORIES
        ]
        self._repository.save(list(self._categories))

    def _commit(self) -> None:
        """Persist the collection, reloading from disk if saving fails."""

        try:
            self._repository.save(list(self._categories))
        except Exception:
            try:
                self.load()
            except Exception as reload_error:  # pragma: no cover - defensive
                self.warnings.append(
                    f"Could not reload lists after a failed save: {reload_error}"
                )
            raise

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #

    def all_categories(self) -> list[Category]:
        """Return lists with the defaults first, then custom lists by name."""

        default_order = {
            entry["id"]: index
            for index, entry in enumerate(settings.DEFAULT_CATEGORIES)
        }

        def order(category: Category) -> tuple[int, int, str]:
            if category.id in default_order:
                return (0, default_order[category.id], category.name.lower())
            return (1, 0, category.name.lower())

        return sorted(self._categories, key=order)

    def get(self, category_id: str | None) -> Category | None:
        """Return a list by id, or ``None``."""

        if not category_id:
            return None
        for category in self._categories:
            if category.id == category_id:
                return category
        return None

    def name_for(self, category_id: str | None) -> str:
        """Return a display name, falling back for missing lists."""

        category = self.get(category_id)
        return category.name if category else settings.FALLBACK_CATEGORY_NAME

    def color_for(self, category_id: str | None) -> str:
        """Return a display colour, falling back to the accent blue."""

        category = self.get(category_id)
        return category.color if category else settings.CATEGORY_COLORS[0]

    def counts(self) -> dict[str, int]:
        """Return the number of **active** tasks per list."""

        counts: dict[str, int] = {category.id: 0 for category in self._categories}
        for task in self._task_manager.active_tasks():
            counts[task.category_id] = counts.get(task.category_id, 0) + 1
        return counts

    def _require(self, category_id: str) -> Category:
        """Return a list or raise a user-facing error."""

        category = self.get(category_id)
        if category is None:
            raise ValidationError("That list could not be found.")
        return category

    def _ensure_unique_name(self, name: str, ignore_id: str | None = None) -> None:
        """Reject duplicate names ignoring case and surrounding spaces."""

        needle = name.strip().casefold()
        for category in self._categories:
            if category.id == ignore_id:
                continue
            if category.name.casefold() == needle:
                raise DuplicateCategoryError(
                    f"You already have a list called “{category.name}”."
                )

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #

    def create(self, name: str, color: str | None = None) -> Category:
        """Create a custom list."""

        clean_name = (name or "").strip()
        if not clean_name:
            raise ValidationError("Give your list a name.")
        self._ensure_unique_name(clean_name)

        chosen = color if is_hex_color(color) else self._next_color()
        category = Category(
            id=new_id("cat"),
            name=clean_name,
            color=chosen,
            is_default=False,
            created_at=now_iso(),
        )
        self._categories.append(category)
        self._commit()
        return category

    def rename(self, category_id: str, name: str) -> Category:
        """Rename a list, keeping its colour and id."""

        category = self._require(category_id)
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValidationError("Give your list a name.")
        self._ensure_unique_name(clean_name, ignore_id=category_id)

        renamed = Category(
            id=category.id,
            name=clean_name,
            color=category.color,
            is_default=category.is_default,
            created_at=category.created_at,
        )
        self._categories = [
            renamed if existing.id == category_id else existing
            for existing in self._categories
        ]
        self._commit()
        return renamed

    def delete(self, category_id: str) -> None:
        """Delete an empty custom list. Default lists and used lists are kept."""

        category = self._require(category_id)
        if category.is_default:
            raise CategoryInUseError(
                "The default lists are permanent. Rename it instead."
            )
        in_use = [
            task
            for task in self._task_manager.all_tasks()
            if task.category_id == category_id
        ]
        if in_use:
            raise CategoryInUseError(
                f"“{category.name}” still contains {len(in_use)} task(s). "
                "Move or delete them first."
            )

        self._categories = [
            existing for existing in self._categories if existing.id != category_id
        ]
        self._commit()

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #

    def _next_color(self) -> str:
        """Pick the first palette colour that is not used yet."""

        used = {category.color.upper() for category in self._categories}
        for color in settings.CATEGORY_COLORS:
            if color.upper() not in used:
                return color
        return settings.CATEGORY_COLORS[len(self._categories) % len(settings.CATEGORY_COLORS)]
