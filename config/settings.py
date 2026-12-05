"""Application-wide configuration values.

Everything that a future maintainer might reasonably want to change lives
here instead of being scattered across modules.  The module deliberately
contains no logic: it is a leaf dependency that every other package may
import safely.
"""

from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------- #
# Identity
# --------------------------------------------------------------------------- #
APP_NAME = "Focus"
APP_TAGLINE = "A calm place for your tasks."
APP_VERSION = "1.0.0"

PROFILE_NAME = "My Workspace"
PROFILE_SUBTITLE = "Local account"

# --------------------------------------------------------------------------- #
# Business rules
# --------------------------------------------------------------------------- #
MAX_ACTIVE_TASKS = 10
"""Hard cap on unfinished tasks.  Enforced by :class:`services.task_manager.TaskManager`."""

MY_DAY_AUTO_PLAN_COUNT = 3
"""How many extra tasks "Plan My Day" pulls in besides overdue/today work."""

REMINDER_LEAD_MINUTES = 60
"""A task starts showing a "due soon" hint this many minutes before its time."""

# --------------------------------------------------------------------------- #
# Validation limits
# --------------------------------------------------------------------------- #
MAX_TITLE_LENGTH = 120
MAX_NOTES_LENGTH = 2000
MAX_CATEGORY_NAME_LENGTH = 24
MAX_SUBTASK_TITLE_LENGTH = 120

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
STYLES_FILE = ASSETS_DIR / "styles.css"

# ``TODO_DATA_DIR`` exists so automated tests can redirect persistence to a
# temporary folder without touching real user data.
_DATA_DIR_OVERRIDE = os.environ.get("TODO_DATA_DIR")
DATA_DIR = Path(_DATA_DIR_OVERRIDE) if _DATA_DIR_OVERRIDE else PROJECT_ROOT / "data"
DATA_FILE = DATA_DIR / "app_data.json"
BACKUP_FILE = DATA_DIR / "app_data.json.bak"

# --------------------------------------------------------------------------- #
# Data format
# --------------------------------------------------------------------------- #
SCHEMA_VERSION = 1
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"
DISPLAY_DATE_FORMAT = "%b %d"

# --------------------------------------------------------------------------- #
# Default lists
# --------------------------------------------------------------------------- #
DEFAULT_CATEGORIES: tuple[dict[str, str], ...] = (
    {"id": "cat_personal", "name": "Personal", "color": "#0084FF"},
    {"id": "cat_work", "name": "Work", "color": "#7C5CFF"},
    {"id": "cat_grocery", "name": "Grocery", "color": "#22C55E"},
)
FALLBACK_CATEGORY_ID = "cat_personal"
FALLBACK_CATEGORY_NAME = "Uncategorized"

CATEGORY_COLORS: tuple[str, ...] = (
    "#0084FF",
    "#7C5CFF",
    "#22C55E",
    "#F59E0B",
    "#EF4444",
    "#0EA5E9",
    "#EC4899",
    "#14B8A6",
)

# --------------------------------------------------------------------------- #
# Navigation
# --------------------------------------------------------------------------- #
VIEW_MY_DAY = "my_day"
VIEW_NEXT_7 = "next_7"
VIEW_ALL = "all"
VIEW_SEARCH = "search"
VIEW_LIST_PREFIX = "list:"


class SessionKeys:
    """Central registry for ``st.session_state`` keys.

    Keeping the keys in one place avoids silent typos that would otherwise
    produce subtle "state resets" bugs.
    """

    CONTROLLER = "controller"
    VIEW = "view"
    DETAILS_TASK_ID = "details_task_id"
    FLASH = "flash_messages"
    QUICK_ADD_NONCE = "quick_add_nonce"
    CONFIRM_DELETE = "confirm_delete_id"
    SEARCH = "sidebar_search"
    FILTER_STATUS = "filter_status"
    FILTER_CATEGORY = "filter_category"
    FILTER_DUE = "filter_due"
    STARTUP_WARNINGS_SHOWN = "startup_warnings_shown"


# --------------------------------------------------------------------------- #
# Filter option values
# --------------------------------------------------------------------------- #
STATUS_OPTIONS: dict[str, str] = {
    "active": "Active",
    "completed": "Completed",
    "all": "All",
}
DUE_OPTIONS: dict[str, str] = {
    "any": "Any time",
    "overdue": "Overdue",
    "today": "Today",
    "week": "Next 7 days",
    "no_date": "No date",
}
