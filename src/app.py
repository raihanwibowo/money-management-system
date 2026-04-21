"""
app.py
------
Main Streamlit entry point for the Money Management System.

Tabs
----
1. 📊 Dashboard        — KPI cards, donut charts, trend line, daily bar chart
2. ➕ Add Transaction  — Form to log income / expenses / savings
3. 📋 Transaction History — Filterable table with inline delete
4. 🎯 Budget Management — Set monthly budgets and track progress
"""

from __future__ import annotations

import calendar
from datetime import date, datetime

import pandas as pd
import streamlit as st

from crud import (
    create_category,
    create_transaction,
    create_user,
    delete_transaction,
    get_all_categories,
    get_budgets_with_actuals,
    get_categories_by_type,
    get_monthly_summary,
    get_spending_by_category,
    get_transactions,
    get_trend_data,
    get_user_by_username,
    upsert_budget,
    verify_password,
)
from dashboard import (
    render_budget_progress,
    render_daily_bar_chart,
    render_income_donut,
    render_kpi_cards,
    render_spending_donut,
    render_summary_bar,
    render_trend_chart,
)
from database import get_engine, get_session

# ─── Page Config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Money Manager",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Ensure schema exists and default categories are seeded (cached — runs once).
get_engine()

# ─── Auth Gate ───────────────────────────────────────────────────────────────
if "user_id" not in st.session_state:
    st.session_state["user_id"] = None
    st.session_state["username"] = None

if st.session_state["user_id"] is None:
    st.title("💰 Money Manager")
    st.markdown("### Welcome! Please log in or create an account.")

    auth_login_tab, auth_reg_tab = st.tabs(["🔑 Login", "📝 Register"])

    with auth_login_tab:
        with st.form("login_form"):
            login_username = st.text_input("Username")
            login_password = st.text_input("Password", type="password")
            login_btn = st.form_submit_button("Login", use_container_width=True)
        if login_btn:
            if not login_username.strip() or not login_password:
                st.error("Please enter your username and password.")
            else:
                _session = get_session()
                try:
                    _user = get_user_by_username(_session, login_username.strip())
                    if _user and verify_password(login_password, _user.password_hash):
                        st.session_state["user_id"] = _user.id
                        st.session_state["username"] = _user.username
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")
                finally:
                    _session.close()

    with auth_reg_tab:
        with st.form("register_form"):
            reg_username = st.text_input("Username")
            reg_password = st.text_input("Password", type="password")
            reg_password2 = st.text_input("Confirm Password", type="password")
            reg_btn = st.form_submit_button("Create Account", use_container_width=True)
        if reg_btn:
            if not reg_username.strip():
                st.error("Please enter a username.")
            elif len(reg_password) < 8:
                st.error("Password must be at least 8 characters.")
            elif reg_password != reg_password2:
                st.error("Passwords do not match.")
            else:
                _session = get_session()
                try:
                    if get_user_by_username(_session, reg_username.strip()):
                        st.error("Username already taken — please choose another.")
                    else:
                        create_user(_session, reg_username.strip(), reg_password)
                        st.success("Account created! You can now log in.")
                finally:
                    _session.close()

    st.stop()

_current_user_id: int = st.session_state["user_id"]

# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("💰 Money Manager")
    st.markdown("---")
    st.markdown(f"👤 **{st.session_state['username']}**")
    now = datetime.now()
    selected_month: int = st.selectbox(
        "Month",
        options=list(range(1, 13)),
        index=now.month - 1,
        format_func=lambda m: datetime(2000, m, 1).strftime("%B"),
    )
    selected_year: int = int(
        st.number_input("Year", min_value=2020, max_value=2035, value=now.year, step=1)
    )

    st.markdown("---")
    if st.button("Logout", use_container_width=True):
        st.session_state["user_id"] = None
        st.session_state["username"] = None
        st.rerun()
    st.caption("Built with Streamlit · PostgreSQL · Plotly")

# ─── Tabs ─────────────────────────────────────────────────────────────────────
tab_dashboard, tab_add, tab_history, tab_budget, tab_split = st.tabs(
    ["📊 Dashboard", "➕ Add Transaction", "📋 Transaction History", "🎯 Budget Management", "✂️ Split Bill"]
)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
with tab_dashboard:
    month_label = datetime(2000, selected_month, 1).strftime("%B")
    st.header(f"Dashboard — {month_label} {selected_year}")

    session = get_session()
    try:
        summary = get_monthly_summary(session, year=selected_year, month=selected_month, user_id=_current_user_id)
        render_kpi_cards(summary)

        st.markdown("---")
        render_summary_bar(summary, key=f"summary_bar_{selected_month}_{selected_year}")

        st.markdown("---")
        col_left, col_right = st.columns(2)
        category_df = get_spending_by_category(session, year=selected_year, month=selected_month, user_id=_current_user_id)

        with col_left:
            render_spending_donut(
                category_df,
                title=f"Expense Breakdown — {month_label}",
                key=f"spending_donut_{selected_month}_{selected_year}",
            )
        with col_right:
            render_income_donut(category_df, key=f"income_donut_{selected_month}_{selected_year}")

        st.markdown("---")
        trend_df = get_trend_data(session, user_id=_current_user_id)
        render_trend_chart(trend_df, key=f"trend_chart_{selected_month}_{selected_year}")

        st.markdown("---")
        last_day = calendar.monthrange(selected_year, selected_month)[1]
        transactions_df = get_transactions(
            session,
            start_date=date(selected_year, selected_month, 1),
            end_date=date(selected_year, selected_month, last_day),
            user_id=_current_user_id,
        )
        render_daily_bar_chart(transactions_df, key=f"daily_bar_{selected_month}_{selected_year}")
    finally:
        session.close()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — ADD TRANSACTION
# ══════════════════════════════════════════════════════════════════════════════
with tab_add:
    st.header("Log a Transaction")

    session = get_session()
    try:
        all_categories = get_all_categories(session)
        # Build a display-label → id mapping
        cat_options: dict[str, int] = {
            f"{c.name}  ({c.type})": c.id for c in all_categories
        }

        # ── Transaction Form ──────────────────────────────────────────────
        # clear_on_submit=True resets every widget inside the form after the
        # user clicks the submit button (st.session_state handles state reset
        # automatically when the form clears).
        with st.form("transaction_form", clear_on_submit=True):
            st.subheader("New Transaction")
            col1, col2 = st.columns(2)

            with col1:
                tx_date = st.date_input("Date", value=date.today())
                tx_amount = st.number_input(
                    "Amount (Rp)", min_value=1000.0, step=1000.0, format="%.0f", value=1000.0
                )

            with col2:
                tx_category_label = st.selectbox(
                    "Category", options=list(cat_options.keys())
                )
                tx_description = st.text_input(
                    "Description (optional)",
                    placeholder="e.g. Lunch at cafe, Monthly rent …",
                )

            submitted = st.form_submit_button("✅ Save Transaction", use_container_width=True)

        if submitted:
            category_id = cat_options[tx_category_label]
            create_transaction(
                session,
                date=tx_date,
                amount=tx_amount,
                category_id=category_id,
                description=tx_description.strip() if tx_description else None,
                user_id=_current_user_id,
            )
            st.toast(f"Saved Rp {tx_amount:,.0f} in {tx_category_label} on {tx_date}.", icon="✅")
            st.rerun()

        # ── Add Custom Category ───────────────────────────────────────────
        st.markdown("---")
        st.subheader("Add a Custom Category")

        with st.form("category_form", clear_on_submit=True):
            col_a, col_b = st.columns(2)
            with col_a:
                new_cat_name = st.text_input("Category Name", placeholder="e.g. Side Business")
            with col_b:
                new_cat_type = st.selectbox("Type", options=["Income", "Expense", "Savings"])

            cat_submitted = st.form_submit_button("Add Category", use_container_width=True)

        if cat_submitted:
            if new_cat_name.strip():
                try:
                    create_category(session, name=new_cat_name, type_=new_cat_type)
                    st.toast(f"Category {new_cat_name} ({new_cat_type}) created!", icon="✅")
                    st.rerun()
                except Exception:
                    st.error(
                        f"Could not create category — **{new_cat_name}** may already exist."
                    )
            else:
                st.warning("Please enter a category name.")
    finally:
        session.close()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — TRANSACTION HISTORY
# ══════════════════════════════════════════════════════════════════════════════
with tab_history:
    st.header("Transaction History")

    # Sync filter defaults with sidebar selection: when year/month changes,
    # reset the stored filter dates so they reflect the new selection.
    _period_key = f"{selected_year}_{selected_month}"
    if st.session_state.get("_hist_period") != _period_key:
        st.session_state["hist_start"] = date(selected_year, selected_month, 1)
        st.session_state["hist_end"] = date(selected_year, selected_month,
                                            calendar.monthrange(selected_year, selected_month)[1])
        st.session_state["_hist_period"] = _period_key

    session = get_session()
    try:
        # ── Filters ───────────────────────────────────────────────────────
        col_f1, col_f2, col_f3 = st.columns(3)
        with col_f1:
            filter_start = st.date_input(
                "From", key="hist_start"
            )
        with col_f2:
            filter_end = st.date_input("To", key="hist_end")
        with col_f3:
            all_cats = get_all_categories(session)
            cat_filter_options: dict[str, int | None] = {"All Categories": None}
            cat_filter_options.update(
                {f"{c.name}  ({c.type})": c.id for c in all_cats}
            )
            selected_cat_label = st.selectbox(
                "Filter by Category", options=list(cat_filter_options.keys())
            )

        category_id_filter = cat_filter_options[selected_cat_label]

        df = get_transactions(
            session,
            start_date=filter_start,
            end_date=filter_end,
            category_id=category_id_filter,
            user_id=_current_user_id,
        )

        if df.empty:
            st.info("No transactions found for the selected filters.")
        else:
            # ── Summary metrics ───────────────────────────────────────────
            total_income = df[df["type"] == "Income"]["amount"].sum()
            total_expense = df[df["type"] == "Expense"]["amount"].sum()
            total_savings = df[df["type"] == "Savings"]["amount"].sum()

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Transactions", len(df))
            m2.metric("Income", f"Rp {total_income:,.0f}")
            m3.metric("Expenses", f"Rp {total_expense:,.0f}")
            m4.metric("Savings", f"Rp {total_savings:,.0f}")

            st.markdown("---")

            # ── Data table ────────────────────────────────────────────────
            display_df = df[["id", "date", "category", "type", "amount", "description"]].copy()
            display_df["amount"] = display_df["amount"].map("Rp {:,.0f}".format)
            display_df.columns = ["ID", "Date", "Category", "Type", "Amount", "Description"]

            st.dataframe(display_df, use_container_width=True, hide_index=True)

            # ── Delete a Transaction ──────────────────────────────────────
            st.markdown("---")
            st.subheader("Delete a Transaction")
            st.caption("Use the ID column from the table above.")

            del_col1, del_col2 = st.columns([2, 1])
            with del_col1:
                delete_id = st.number_input(
                    "Transaction ID", min_value=1, step=1, key="delete_id"
                )
            with del_col2:
                st.write("")  # vertical spacer
                st.write("")
                delete_clicked = st.button(
                    "🗑️ Delete", key="delete_btn", use_container_width=True
                )

            if delete_clicked:
                success = delete_transaction(session, int(delete_id))
                if success:
                    st.success(f"Transaction #{int(delete_id)} deleted successfully.")
                    st.rerun()
                else:
                    st.error(f"No transaction found with ID {int(delete_id)}.")
    finally:
        session.close()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 — BUDGET MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════
with tab_budget:
    month_label = datetime(2000, selected_month, 1).strftime("%B")
    st.header(f"Budget Management — {month_label} {selected_year}")

    session = get_session()
    try:
        # ── Progress bars for existing budgets ────────────────────────────
        budget_df = get_budgets_with_actuals(
            session, month=selected_month, year=selected_year, user_id=_current_user_id
        )
        render_budget_progress(budget_df)

        st.markdown("---")

        # ── Set / Update Budget Form ──────────────────────────────────────
        st.subheader("Set / Update a Budget")

        expense_cats = get_categories_by_type(session, "Expense")
        savings_cats = get_categories_by_type(session, "Savings")
        budget_cat_options: dict[str, int] = {
            f"{c.name}  ({c.type})": c.id for c in (expense_cats + savings_cats)
        }

        if not budget_cat_options:
            st.warning("No Expense or Savings categories found. Add categories first.")
        else:
            with st.form("budget_form", clear_on_submit=True):
                col_b1, col_b2 = st.columns(2)
                with col_b1:
                    budget_cat_label = st.selectbox(
                        "Category", options=list(budget_cat_options.keys())
                    )
                with col_b2:
                    budget_limit = st.number_input(
                        f"Monthly Limit (Rp) — {month_label} {selected_year}",
                        min_value=10000.0,
                        step=10000.0,
                        format="%.0f",
                        value=100000.0,
                    )

                budget_submitted = st.form_submit_button(
                    "💾 Save Budget", use_container_width=True
                )

            if budget_submitted:
                cat_id = budget_cat_options[budget_cat_label]
                upsert_budget(
                    session,
                    category_id=cat_id,
                    month=selected_month,
                    year=selected_year,
                    limit_amount=budget_limit,
                    user_id=_current_user_id,
                )
                st.success(
                    f"Budget for **{budget_cat_label}** set to **Rp {budget_limit:,.0f}** "
                    f"for {month_label} {selected_year}."
                )
                st.rerun()
    finally:
        session.close()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 — SPLIT BILL
# ══════════════════════════════════════════════════════════════════════════════
with tab_split:
    st.header("✂️ Split Bill Calculator")

    split_mode = st.radio(
        "Split Mode",
        ["Equal Split", "Itemized Split"],
        horizontal=True,
        key="split_mode",
    )

    st.markdown("---")
    st.subheader("Participants")

    num_people = int(
        st.number_input(
            "Number of people", min_value=2, max_value=20, value=2, step=1, key="split_num_people"
        )
    )

    name_cols = st.columns(min(num_people, 4))
    participant_names: list[str] = []
    for _i in range(num_people):
        _default = f"Person {_i + 1}"
        _entered = name_cols[_i % 4].text_input(
            f"Person {_i + 1}", value=_default, key=f"split_person_{_i}"
        )
        participant_names.append(_entered.strip() or _default)

    st.markdown("---")

    # ── Equal Split ───────────────────────────────────────────────────────
    if split_mode == "Equal Split":
        st.subheader("Bill Details")
        bc1, bc2, bc3 = st.columns(3)
        with bc1:
            eq_bill = st.number_input(
                "Total Bill (Rp)", min_value=0.0, step=1000.0, format="%.0f",
                value=0.0, key="eq_bill",
            )
        with bc2:
            eq_tip_pct = st.number_input(
                "Tip (%)", min_value=0.0, max_value=100.0, step=0.5,
                value=0.0, key="eq_tip",
            )
        with bc3:
            eq_discount = st.number_input(
                "Discount (Rp)", min_value=0.0, step=1000.0, format="%.0f",
                value=0.0, key="eq_disc",
            )

        eq_tip_amount = eq_bill * eq_tip_pct / 100.0
        eq_grand = max(eq_bill + eq_tip_amount - eq_discount, 0.0)
        eq_per_person = eq_grand / num_people if num_people > 0 else 0.0

        st.markdown("---")
        st.subheader("Result")
        rm1, rm2, rm3 = st.columns(3)
        rm1.metric("Grand Total", f"Rp {eq_grand:,.0f}")
        rm2.metric("Tip Added", f"Rp {eq_tip_amount:,.0f}")
        rm3.metric("Each Person Pays", f"Rp {eq_per_person:,.0f}")

        split_df = pd.DataFrame(
            {
                "Participant": participant_names,
                "Amount to Pay": [f"Rp {eq_per_person:,.0f}"] * num_people,
            }
        )
        st.dataframe(split_df, use_container_width=True, hide_index=True)

        if eq_per_person > 0:
            st.markdown("---")
            st.subheader("Log Your Share as an Expense")
            session = get_session()
            try:
                expense_cats_eq = get_categories_by_type(session, "Expense")
            finally:
                session.close()

            if not expense_cats_eq:
                st.warning("No Expense categories found. Add one in the Add Transaction tab first.")
            else:
                eq_cat_opts = {f"{c.name}  ({c.type})": c.id for c in expense_cats_eq}
                with st.form("eq_log_form", clear_on_submit=True):
                    lc1, lc2, lc3 = st.columns(3)
                    with lc1:
                        eq_log_date = st.date_input("Date", value=date.today())
                    with lc2:
                        eq_log_cat = st.selectbox("Category", options=list(eq_cat_opts.keys()))
                    with lc3:
                        eq_log_desc = st.text_input(
                            "Description", value="Split bill", placeholder="e.g. Dinner split"
                        )
                    st.info(f"Amount to log: **Rp {eq_per_person:,.0f}**")
                    eq_log_btn = st.form_submit_button("💾 Save to Transactions", use_container_width=True)

                if eq_log_btn:
                    session = get_session()
                    try:
                        create_transaction(
                            session,
                            date=eq_log_date,
                            amount=eq_per_person,
                            category_id=eq_cat_opts[eq_log_cat],
                            description=eq_log_desc.strip() or "Split bill",
                            user_id=_current_user_id,
                        )
                        st.toast(f"Saved Rp {eq_per_person:,.0f} split bill expense!", icon="✅")
                        st.rerun()
                    finally:
                        session.close()

    # ── Itemized Split ────────────────────────────────────────────────────
    else:
        if "split_items" not in st.session_state:
            st.session_state["split_items"] = []

        st.subheader("Add Items")
        with st.form("split_item_form", clear_on_submit=True):
            fc1, fc2, fc3 = st.columns([3, 2, 3])
            with fc1:
                new_item_name = st.text_input("Item Name", placeholder="e.g. Sushi, Pizza…")
            with fc2:
                new_item_price = st.number_input(
                    "Price (Rp)", min_value=0.0, step=1000.0, format="%.0f", value=0.0
                )
            with fc3:
                new_item_assignees = st.multiselect(
                    "Split Between", options=participant_names, default=participant_names
                )
            add_item_btn = st.form_submit_button("➕ Add Item", use_container_width=True)

        if add_item_btn:
            if not new_item_name.strip():
                st.warning("Please enter an item name.")
            elif new_item_price <= 0:
                st.warning("Please enter a price greater than Rp 0.")
            elif not new_item_assignees:
                st.warning("Please assign the item to at least one person.")
            else:
                st.session_state["split_items"].append(
                    {
                        "item": new_item_name.strip(),
                        "price": new_item_price,
                        "assignees": list(new_item_assignees),
                    }
                )
                st.rerun()

        if st.session_state["split_items"]:
            items_display = [
                {
                    "Item": row["item"],
                    "Price (Rp)": f"Rp {row['price']:,.0f}",
                    "Split Between": ", ".join(row["assignees"]),
                    "Per Person (Rp)": f"Rp {row['price'] / len(row['assignees']):,.0f}",
                }
                for row in st.session_state["split_items"]
            ]
            st.dataframe(pd.DataFrame(items_display), use_container_width=True, hide_index=True)

            if st.button("🗑️ Clear All Items", key="clear_split_items"):
                st.session_state["split_items"] = []
                st.rerun()

            st.markdown("---")
            tc1, tc2 = st.columns(2)
            with tc1:
                item_tip_pct = st.number_input(
                    "Tip (%)", min_value=0.0, max_value=100.0, step=0.5, value=0.0, key="item_tip"
                )
            with tc2:
                item_discount = st.number_input(
                    "Discount (Rp)", min_value=0.0, step=1000.0, format="%.0f", value=0.0, key="item_disc"
                )

            # Per-person calculation
            person_totals: dict[str, float] = {name: 0.0 for name in participant_names}
            for row in st.session_state["split_items"]:
                if row["assignees"]:
                    per_share = row["price"] / len(row["assignees"])
                    for assignee in row["assignees"]:
                        if assignee in person_totals:
                            person_totals[assignee] += per_share

            item_subtotal = sum(person_totals.values())
            if item_subtotal > 0:
                tip_total = item_subtotal * item_tip_pct / 100.0
                disc_capped = min(item_discount, item_subtotal)
                factor = (item_subtotal + tip_total - disc_capped) / item_subtotal
                person_totals = {name: amt * factor for name, amt in person_totals.items()}

            item_grand = sum(person_totals.values())

            st.subheader("Result")
            result_cols = st.columns(min(num_people, 4))
            for _idx, (_name, _amt) in enumerate(person_totals.items()):
                result_cols[_idx % 4].metric(_name, f"Rp {_amt:,.0f}")

            st.markdown(f"**Grand Total: Rp {item_grand:,.0f}**")

            # ── Log share as expense ──────────────────────────────────────
            st.markdown("---")
            st.subheader("Log Your Share as an Expense")

            item_log_person = st.selectbox(
                "Select your name", options=participant_names, key="item_log_person"
            )
            item_log_amount = person_totals.get(item_log_person, 0.0)

            session = get_session()
            try:
                expense_cats_item = get_categories_by_type(session, "Expense")
            finally:
                session.close()

            if not expense_cats_item:
                st.warning("No Expense categories found. Add one in the Add Transaction tab first.")
            elif item_log_amount > 0:
                item_cat_opts = {f"{c.name}  ({c.type})": c.id for c in expense_cats_item}
                with st.form("item_log_form", clear_on_submit=True):
                    il1, il2, il3 = st.columns(3)
                    with il1:
                        item_log_date = st.date_input("Date", value=date.today())
                    with il2:
                        item_log_cat = st.selectbox("Category", options=list(item_cat_opts.keys()))
                    with il3:
                        item_log_desc = st.text_input(
                            "Description", value="Split bill", placeholder="e.g. Dinner split"
                        )
                    st.info(f"**{item_log_person}**'s share: **Rp {item_log_amount:,.0f}**")
                    item_log_btn = st.form_submit_button("💾 Save to Transactions", use_container_width=True)

                if item_log_btn:
                    session = get_session()
                    try:
                        create_transaction(
                            session,
                            date=item_log_date,
                            amount=item_log_amount,
                            category_id=item_cat_opts[item_log_cat],
                            description=item_log_desc.strip() or "Split bill",
                            user_id=_current_user_id,
                        )
                        st.toast(
                            f"Saved {item_log_person}'s share: Rp {item_log_amount:,.0f}!", icon="✅"
                        )
                        st.rerun()
                    finally:
                        session.close()
        else:
            st.info("Add items above to calculate the split.")
