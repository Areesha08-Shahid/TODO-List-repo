"""Main dashboard: header, filters, task groups and quick add."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from config import settings
from config.settings import SessionKeys
from controllers.app_controller import AppController, ViewData
from ui import components, quick_add, theme
from ui.task_card import render_task_card
from utils.helpers import escape


# --------------------------------------------------------------------------- #
# Filters
# --------------------------------------------------------------------------- #


def _clear_filters() -> None:
    """Reset all filter widgets (runs before the next script render)."""

    st.session_state[SessionKeys.FILTER_STATUS] = "active"
    st.session_state[SessionKeys.FILTER_CATEGORY] = ""
    st.session_state[SessionKeys.FILTER_DUE] = "any"


def _render_filters(controller: AppController) -> dict[str, str]:
    """Render the filter row and return the selected values."""

    status = st.session_state.get(SessionKeys.FILTER_STATUS, "active")
    category_id = st.session_state.get(SessionKeys.FILTER_CATEGORY, "")
    due = st.session_state.get(SessionKeys.FILTER_DUE, "any")

    filtered = status != "active" or bool(category_id) or due != "any"
    title = "Filters · active" if filtered else "Filters"

    with st.expander(title, expanded=False):
        status_col, list_col, due_col, reset_col = st.columns(
            [1.1, 1.1, 1.2, 0.7], vertical_alignment="bottom"
        )
        with status_col:
            status = st.selectbox(
                "Status",
                options=list(settings.STATUS_OPTIONS),
                format_func=lambda key: settings.STATUS_OPTIONS.get(key, key),
                key=SessionKeys.FILTER_STATUS,
            )
        with list_col:
            category_options = [""] + [
                category.id for category in controller.category_options()
            ]
            stored_category = st.session_state.get(SessionKeys.FILTER_CATEGORY, "")
            if stored_category not in category_options:
                st.session_state[SessionKeys.FILTER_CATEGORY] = ""
            category_id = st.selectbox(
                "List",
                options=category_options,
                format_func=lambda cid: (
                    "All lists" if not cid else controller.category_manager.name_for(cid)
                ),
                key=SessionKeys.FILTER_CATEGORY,
            )
        with due_col:
            due = st.selectbox(
                "Due",
                options=list(settings.DUE_OPTIONS),
                format_func=lambda key: settings.DUE_OPTIONS.get(key, key),
                key=SessionKeys.FILTER_DUE,
            )
        with reset_col:
            st.button(
                "Clear",
                key="clear_filters",
                width="stretch",
                on_click=_clear_filters,
            )

    return {"status": status, "category": category_id, "due": due}


# --------------------------------------------------------------------------- #
# Header, alerts
# --------------------------------------------------------------------------- #


def _plan_callback(controller: AppController) -> None:
    """Queue “Plan My Day” and report the outcome."""

    result = controller.plan_my_day()
    theme.push_flash("success" if result.ok else result.level, result.message)


def _render_header(controller: AppController, data: ViewData) -> None:
    """Page title on the left, Plan My Day on the right."""

    title_col, action_col = st.columns([0.76, 0.24], vertical_alignment="center")
    with title_col:
        components.page_header(data.title, data.subtitle)
    with action_col:
        st.button(
            "✨ Plan My Day",
            key="plan_my_day",
            width="stretch",
            on_click=_plan_callback,
            args=(controller,),
        )


@st.fragment(run_every=60)
def _reminder_banner(controller: AppController) -> None:
    """Keep overdue / due-soon notices fresh without a full page rerun."""

    alerts = controller.reminder_alerts()
    for alert in alerts[:3]:
        st.markdown(
            f'<div class="alert alert--{escape(alert.level)}">'
            f"{escape(alert.message)}</div>",
            unsafe_allow_html=True,
        )


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #


def _completed_section(controller: AppController, tasks) -> None:
    """Render completed tasks inside a collapsed section."""

    if not tasks:
        return
    with st.expander(f"Completed · {len(tasks)}", expanded=False):
        for task in tasks:
            render_task_card(controller, task, show_category=True)


def render_dashboard(controller: AppController, view: str) -> None:
    """Render the full main canvas for the active view."""

    now = datetime.now()

    show_filters = view == settings.VIEW_ALL or view.startswith(
        settings.VIEW_LIST_PREFIX
    )
    filters = _render_filters(controller) if show_filters else {"status": "all"}

    search = st.session_state.get(SessionKeys.SEARCH, "")
    data = controller.build_view(view, search=search, filters=filters)

    _render_header(controller, data)
    components.limit_banner(controller.limit_info())
    _reminder_banner(controller)

    show_category_chip = view in {settings.VIEW_ALL, settings.VIEW_SEARCH}

    for group in data.groups:
        components.section_header(group.title, len(group.tasks))
        for task in group.tasks:
            render_task_card(
                controller,
                task,
                now,
                show_category=show_category_chip,
            )

    _completed_section(controller, data.completed)

    if not data.groups and not data.completed:
        components.empty_state(
            "◎",
            "Nothing here yet",
            data.empty_hint or "Add your first task with the bar below.",
        )

    quick_add.render_quick_add(controller)
