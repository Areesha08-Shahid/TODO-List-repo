"""Small, shared HTML rendering helpers for the dashboard."""

from __future__ import annotations

import streamlit as st

from config import settings
from utils.helpers import escape, is_hex_color


# --------------------------------------------------------------------------- #
# Building blocks
# --------------------------------------------------------------------------- #


def dot(color: str) -> str:
    """Return a coloured dot element, falling back to the accent colour."""

    safe_color = color if is_hex_color(color) else settings.CATEGORY_COLORS[0]
    return f'<span class="dot" style="background:{safe_color}"></span>'


def chip(text: str, *, dot_color: str | None = None, variant: str = "") -> str:
    """Return a small pill element as HTML."""

    classes = "chip"
    if variant:
        classes += f" chip--{variant}"
    dot_html = dot(dot_color) if dot_color else ""
    return f'<span class="{classes}">{dot_html}{escape(text)}</span>'


def page_header(title: str, subtitle: str) -> None:
    """Render the main page title and subtitle."""

    st.markdown(
        f'<div><div class="page-title">{escape(title)}</div>'
        f'<div class="page-sub">{escape(subtitle)}</div></div>',
        unsafe_allow_html=True,
    )


def section_header(title: str, count: int | None = None, hint: str = "") -> None:
    """Render a section heading with an optional count pill."""

    count_html = (
        f'<span class="section-count">{int(count)}</span>' if count is not None else ""
    )
    hint_html = f'<span class="section-hint">{escape(hint)}</span>' if hint else ""
    st.markdown(
        f'<div class="section-head"><span class="section-title">{escape(title)}</span>'
        f"{count_html}{hint_html}</div>",
        unsafe_allow_html=True,
    )


def empty_state(icon: str, title: str, hint: str) -> None:
    """Render a calm, centred empty state."""

    st.markdown(
        f'<div class="empty"><div class="empty-icon">{escape(icon)}</div>'
        f'<div class="empty-title">{escape(title)}</div>'
        f'<div class="empty-hint">{escape(hint)}</div></div>',
        unsafe_allow_html=True,
    )


def notice(message: str, variant: str = "warning") -> None:
    """Render a slim inline notice."""

    css_class = "notice"
    if variant == "danger":
        css_class += " notice--danger"
    elif variant == "accent":
        css_class += " notice--accent"
    st.markdown(
        f'<div class="{css_class}">{escape(message)}</div>',
        unsafe_allow_html=True,
    )


def limit_banner(limit: dict[str, int | bool]) -> None:
    """Explain the active-task limit when it is reached."""

    active = int(limit.get("active", 0))
    maximum = int(limit.get("maximum", settings.MAX_ACTIVE_TASKS))
    if not limit.get("at_limit"):
        return
    if limit.get("over_limit"):
        notice(
            f"Your data contains {active} active tasks, above the limit of {maximum}. "
            "Complete or delete tasks to get back under the limit.",
            "danger",
        )
        return
    notice(
        f"You're at {active} of {maximum} active tasks. Complete or delete one to "
        "free a slot — the limit keeps your day realistic.",
        "warning",
    )
