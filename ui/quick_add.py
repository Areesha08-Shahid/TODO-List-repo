"""Bottom quick-add bar.

A plain ``st.form`` guarantees that only a real submit creates a task.
``clear_on_submit`` clears the fields, the nonce rotates widget keys so no
stale value can be re-submitted, and the controller de-duplicates repeated
request ids.  Those three layers prevent duplicate tasks caused by reruns.
"""

from __future__ import annotations

from uuid import uuid4

import streamlit as st

from config.settings import SessionKeys
from controllers.app_controller import AppController
from ui import theme
from utils.helpers import escape


def render_quick_add(controller: AppController) -> None:
    """Render the floating pill-style capture bar."""

    nonce = int(st.session_state.setdefault(SessionKeys.QUICK_ADD_NONCE, 0))
    limit = controller.limit_info()
    categories = controller.category_options()

    if not categories:
        st.warning("Create a list in the sidebar before adding tasks.")
        return

    category_ids = [category.id for category in categories]
    list_key = f"qa_list_{nonce}"
    if st.session_state.get(list_key) not in category_ids:
        st.session_state[list_key] = category_ids[0]

    with st.container(key="quick_add_bar"):
        with st.form(key=f"quick_add_form_{nonce}", clear_on_submit=True, border=False):
            title_col, list_col, date_col, button_col = st.columns(
                [4.4, 1.6, 1.5, 0.9], vertical_alignment="bottom"
            )

            with title_col:
                title = st.text_input(
                    "New task",
                    placeholder="I want to...",
                    key=f"qa_title_{nonce}",
                    label_visibility="collapsed",
                )

            with list_col:
                selected_id = st.selectbox(
                    "List",
                    options=category_ids,
                    format_func=lambda cid: controller.category_manager.name_for(cid),
                    key=list_key,
                    label_visibility="collapsed",
                )

            with date_col:
                due_date = st.date_input(
                    "Due date",
                    value=None,
                    key=f"qa_date_{nonce}",
                    format="MM/DD/YYYY",
                    label_visibility="collapsed",
                    help="Optional due date",
                )

            with button_col:
                submitted = st.form_submit_button(
                    "Add", type="primary", width="stretch"
                )

        if limit["at_limit"]:
            st.markdown(
                f'<div class="qa-hint">{escape("You are at 10 of 10 active tasks — complete or delete one to add another.")}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="qa-caption">{int(limit["remaining"])} active slot(s) left</div>',
                unsafe_allow_html=True,
            )

    if submitted:
        clean_title = (title or "").strip()
        if not clean_title:
            theme.push_flash("warning", "Give your task a title first.")
            return

        result = controller.create_task(
            clean_title,
            selected_id,
            due_date=due_date,
            request_id=uuid4().hex,
        )
        if result.ok:
            st.session_state[SessionKeys.QUICK_ADD_NONCE] = nonce + 1
            theme.push_flash(result.level, result.message)
            st.rerun()
        else:
            theme.push_flash(result.level, result.message)
