"""Application exception hierarchy.

Services raise these instead of generic ``ValueError`` so callers can react
to a specific failure (for example, show a friendly limit warning) without
string matching.
"""

from __future__ import annotations


class TodoAppError(Exception):
    """Base class for every expected, user-facing application error."""

    default_message = "Something went wrong."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.default_message)
        self.message = message or self.default_message

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


class ValidationError(TodoAppError):
    """Raised when user input or stored data fails a validation rule."""

    default_message = "Please check the information you entered."


class ActiveTaskLimitError(TodoAppError):
    """Raised when an operation would exceed the 10 active task limit."""

    default_message = "You already have 10 active tasks."


class TaskNotFoundError(TodoAppError):
    """Raised when a task id does not exist in the current dataset."""

    default_message = "That task could not be found."


class SubtaskNotFoundError(TodoAppError):
    """Raised when a subtask id does not exist inside a task."""

    default_message = "That subtask could not be found."


class DuplicateCategoryError(ValidationError):
    """Raised when a list name collides with an existing list."""

    default_message = "A list with that name already exists."


class CategoryInUseError(ValidationError):
    """Raised when deleting a list that still contains tasks."""

    default_message = "This list still contains tasks."


class DataIntegrityError(TodoAppError):
    """Raised when the in-memory dataset breaks a structural invariant."""

    default_message = "The saved data is not consistent."


class StorageError(TodoAppError):
    """Raised when the JSON file cannot be read or written safely."""

    default_message = "Your data file could not be accessed."
