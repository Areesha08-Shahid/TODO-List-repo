"""Small, dependency-free helper functions shared across the app.

Only formatting and parsing live here.  Business rules belong in services.
"""

from __future__ import annotations

import html
import re
import uuid
from datetime import date, datetime, time, timedelta

from utils.exceptions import ValidationError

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# --------------------------------------------------------------------------- #
# Time
# --------------------------------------------------------------------------- #


def now_iso() -> str:
    """Return the current local time as a second-precision ISO-8601 string."""

    return datetime.now().replace(microsecond=0).isoformat()


def today() -> date:
    """Return today's local date (wrapped for easy monkeypatching in tests)."""

    return date.today()


def parse_date(value: date | datetime | str | None) -> date | None:
    """Normalise ``value`` to a :class:`datetime.date`, or ``None``.

    Raises:
        ValidationError: if the value is a string that is not ``YYYY-MM-DD``.
    """

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return datetime.strptime(value.strip(), "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValidationError(f"'{value}' is not a valid date.") from exc
    raise ValidationError("Unsupported date value.")


def parse_time(value: time | datetime | str | None) -> time | None:
    """Normalise ``value`` to a :class:`datetime.time`, or ``None``."""

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.time().replace(microsecond=0)
    if isinstance(value, time):
        return value.replace(microsecond=0)
    if isinstance(value, str):
        try:
            return datetime.strptime(value.strip(), "%H:%M").time()
        except ValueError as exc:
            raise ValidationError(f"'{value}' is not a valid time.") from exc
    raise ValidationError("Unsupported time value.")


def date_to_str(value: date | datetime | str | None) -> str | None:
    """Serialise a date for JSON storage."""

    parsed = parse_date(value)
    return parsed.strftime("%Y-%m-%d") if parsed else None


def time_to_str(value: time | datetime | str | None) -> str | None:
    """Serialise a time for JSON storage (seconds are always dropped)."""

    parsed = parse_time(value)
    return parsed.strftime("%H:%M") if parsed else None


def combine_datetime(due_date: str | None, due_time: str | None) -> datetime | None:
    """Combine stored date/time strings into a single datetime.

    Tasks without a time are considered due at the end of their day.
    """

    parsed_date = parse_date(due_date)
    if parsed_date is None:
        return None
    parsed_time = parse_time(due_time) or time(23, 59)
    return datetime.combine(parsed_date, parsed_time)


def humanize_delta(delta: timedelta) -> str:
    """Render a duration as a compact human label, e.g. ``2h 15m``."""

    total_minutes = max(0, int(delta.total_seconds() // 60))
    days, remainder = divmod(total_minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h" if hours else f"{days}d"
    if hours:
        return f"{hours}h {minutes}m" if minutes else f"{hours}h"
    return f"{minutes}m"


def format_time_label(value: time | None) -> str:
    """Format a time for display, e.g. ``5:30 PM``."""

    if value is None:
        return ""
    return value.strftime("%I:%M %p").lstrip("0")


def day_label(target: date, reference: date | None = None) -> str:
    """Return ``Today`` / ``Tomorrow`` / ``Mon, Dec 08`` for a date."""

    reference = reference or today()
    if target == reference:
        return "Today"
    if target == reference + timedelta(days=1):
        return "Tomorrow"
    return target.strftime("%a, %b %d")


# --------------------------------------------------------------------------- #
# Identity and text
# --------------------------------------------------------------------------- #


def new_id(prefix: str) -> str:
    """Generate a collision-resistant, readable identifier."""

    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def initials(name: str) -> str:
    """Return up to two uppercase initials for an avatar bubble."""

    parts = [part for part in (name or "").split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def escape(value: object) -> str:
    """Escape text that will be embedded in an HTML string."""

    return html.escape("" if value is None else str(value), quote=True)


def truncate(value: str, limit: int) -> str:
    """Shorten a string for compact display without cutting mid-word."""

    text = (value or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def is_hex_color(value: str | None) -> bool:
    """Return ``True`` for values like ``#0084FF``."""

    return bool(value and _HEX_COLOR_RE.match(value))


def as_bool(value: object, default: bool = False) -> bool:
    """Interpret booleans coming from JSON or legacy data leniently."""

    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default
