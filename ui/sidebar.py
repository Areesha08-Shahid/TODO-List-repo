"""Left sidebar: profile, search, navigation and list management."""

from __future__ import annotations

import streamlit as st

from config import settings
from config.settings import SessionKeys
from controllers.app_controller import AppController
from ui import components, theme
from utils.helpers import escape, initials


# --------------------------------------------------------------------------- #
# Callbacks
# --------------------------------------------------------------------------- #


def _navigate(view: str) -> None:
    """Switch the active view and clear the search box."""

    st.session_state[SessionKeys.VIEW] = view
    st.session_state[SessionKeys.SEARCH] = ""


def _on_search_change() -> None:
    """Route to search results as soon as the user types."""

    query = (st.session_state.get(SessionKeys.SEARCH) or "").strip()
    if query:
        st.session_state[SessionKeys.VIEW] = settings.VIEW_SEARCH
    elif st.session_state.get(SessionKeys.VIEW) == settings.VIEW_SEARCH:
        st.session_state[SessionKeys.VIEW] = settings.VIEW_MY_DAY


# --------------------------------------------------------------------------- #
# Pieces
# --------------------------------------------------------------------------- #


def _profile() -> None:
    """Render the cosmetic local profile header."""

    st.markdown(
        f'<div class="profile"><div class="avatar">{escape(initials(settings.PROFILE_NAME))}</div>'
        f'<div><div class="profile-name">{escape(settings.PROFILE_NAME)}</div>'
        f'<div class="profile-sub">{escape(settings.PROFILE_SUBTITLE)}</div></div></div>',
        unsafe_allow_html=True,
    )


def _slug(view: str) -> str:
    """Make a view name safe for use inside a widget key."""

    return view.replace(":", "_").replace(" ", "_")


def _nav_row(
    label: str,
    view: str,
    count: int,
    *,
    color: str | None = None,
    glyph: str = "•",
) -> None:
    """Render one navigation row: marker, button and count badge."""

    is_active = st.session_state.get(SessionKeys.VIEW) == view
    marker_col, button_col, count_col = st.columns(
        [0.1, 0.72, 0.18], vertical_alignment="center", gap="small"
    )

    with marker_col:
        if color:
            st.markdown(components.dot(color), unsafe_allow_html=True)
        else:
            st.markdown(
                f'<span class="nav-glyph">{escape(glyph)}</span>',
                unsafe_allow_html=True,
            )

    with button_col:
        st.button(
            label,
            key=f"nav_{_slug(view)}",
            width="stretch",
            type="primary" if is_active else "secondary",
            on_click=_navigate,
            args=(view,),
        )

    with count_col:
        st.markdown(
            f'<div class="nav-count">{int(count)}</div>', unsafe_allow_html=True
        )


def _manage_lists(controller: AppController) -> None:
    """Create, rename and delete lists without leaving the sidebar."""

    with st.expander("Manage lists", expanded=False):
        categories = controller.category_options()
        category_ids = [category.id for category in categories]

        if category_ids:
            stored = st.session_state.get("manage_list_select")
            if stored not in category_ids:
                st.session_state["manage_list_select"] = category_ids[0]

            selected_id = st.selectbox(
                "List",
                options=category_ids,
                format_func=lambda cid: controller.category_manager.name_for(cid),
                key="manage_list_select",
                label_visibility="collapsed",
            )
            selected = controller.get_category(selected_id)

            if selected is not None:
                new_name = st.text_input(
                    "New name",
                    value=selected.name,
                    key=f"rename_{selected.id}",
                    label_visibility="collapsed",
                )
                rename_col, delete_col = st.columns(2)

                with rename_col:
                    if st.button(
                        "Rename",
                        key=f"rename_btn_{selected.id}",
                        width="stretch",
                    ):
                        result = controller.rename_category(selected.id, new_name)
                        theme.push_flash(
                            "success" if result.ok else result.level, result.message
                        )
                        st.rerun()

                with delete_col:
                    if st.button(
                        "Delete",
                        key=f"delete_btn_{selected.id}",
                        width="stretch",
                        disabled=selected.is_default,
                    ):
                        result = controller.delete_category(selected.id)
                        if result.ok and st.session_state.get(
                            SessionKeys.VIEW
                        ) == f"{settings.VIEW_LIST_PREFIX}{selected.id}":
                            st.session_state[SessionKeys.VIEW] = settings.VIEW_ALL
                        theme.push_flash(
                            "success" if result.ok else result.level, result.message
                        )
                        st.rerun()

                if selected.is_default:
                    st.caption("Default lists can be renamed but not deleted.")

        with st.form("create_list_form", clear_on_submit=True):
            new_list_name = st.text_input(
                "New list",
                placeholder="New list name",
                key="new_list_name",
                label_visibility="collapsed",
            )
            created = st.form_submit_button("Create list", width="stretch")
            if created:
                result = controller.create_category(new_list_name)
                if result.ok:
                    theme.push_flash("success", result.message)
                    st.rerun()
                else:
                    st.warning(result.message)


def _capacity(controller: AppController) -> None:
    """Show how many active tasks exist against the hard limit."""

    limit = controller.limit_info()
    active = int(limit["active"])
    maximum = int(limit["maximum"])
    st.markdown('<div class="side-label">Capacity</div>', unsafe_allow_html=True)
    st.progress(
        min(1.0, active / maximum) if maximum else 0.0,
        text=f"{active} of {maximum} active tasks",
    )
    if limit["at_limit"]:
        st.markdown(
            '<div class="side-footer">Limit reached — complete or delete a task to add another.</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="side-footer">{int(limit["remaining"])} slot(s) free. '
            "Completed tasks never count.</div>",
            unsafe_allow_html=True,
        )


def _about(controller: AppController) -> None:
    """Troubleshooting and data-location information."""

    with st.expander("About & data", expanded=False):
        st.caption(
            f"{settings.APP_NAME} v{settings.APP_VERSION} · local JSON storage"
        )
        st.code(controller.data_location(), language=None)
        st.caption("Delete this file to reset the workspace (a backup is kept).")


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def render_sidebar(controller: AppController) -> None:
    """Render the complete sidebar."""

    counts = controller.sidebar_counts()

    with st.sidebar:
        _profile()

        st.text_input(
            "Search tasks",
            placeholder="Search tasks…",
            key=SessionKeys.SEARCH,
            label_visibility="collapsed",
            on_change=_on_search_change,
        )

        st.markdown('<div class="side-label">Views</div>', unsafe_allow_html=True)
        _nav_row(
            "My Day", settings.VIEW_MY_DAY, counts["my_day"], glyph="☀"
        )
        _nav_row(
            "Next 7 Days", settings.VIEW_NEXT_7, counts["next_7"], glyph="▤"
        )
        _nav_row("All Tasks", settings.VIEW_ALL, counts["all"], glyph="≡")

        st.markdown('<div class="side-label">Lists</div>', unsafe_allow_html=True)
        list_counts = counts["lists"]
        for category in controller.category_options():
            _nav_row(
                category.name,
                f"{settings.VIEW_LIST_PREFIX}{category.id}",
                list_counts.get(category.id, 0),
                color=category.color,
            )

        _manage_lists(controller)

        st.markdown('<div class="side-divider"></div>', unsafe_allow_html=True)
        _capacity(controller)
        _about(controller)
