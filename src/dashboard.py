"""
dashboard.py
------------
All Plotly / Streamlit visualisation helpers.  Each function accepts a
DataFrame (or dict) produced by crud.py and renders directly into the
active Streamlit context.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ─── Colour palette ───────────────────────────────────────────────────────────
_TYPE_COLOURS: dict[str, str] = {
    "Income": "#2ECC71",
    "Expense": "#E74C3C",
    "Savings": "#3498DB",
}


# ─── KPI Cards ────────────────────────────────────────────────────────────────

def render_kpi_cards(summary: dict[str, float]) -> None:
    """
    Display four metric cards: Income, Expenses, Savings, and Net Balance.

    Parameters
    ----------
    summary:
        Mapping of ``{"Income": float, "Expense": float, "Savings": float}``
        as returned by ``crud.get_monthly_summary``.
    """
    income = summary.get("Income", 0.0)
    expense = summary.get("Expense", 0.0)
    savings = summary.get("Savings", 0.0)
    net = income - expense - savings

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("💵 Total Income", f"Rp {income:,.0f}")
    col2.metric("💸 Total Expenses", f"Rp {expense:,.0f}")
    col3.metric("🏦 Total Savings", f"Rp {savings:,.0f}")
    col4.metric(
        "📈 Net Balance",
        f"Rp {net:,.0f}",
        delta=f"Rp {net:,.0f}",
        delta_color="normal" if net >= 0 else "inverse",
    )


# ─── Donut Charts ─────────────────────────────────────────────────────────────

def render_spending_donut(df: pd.DataFrame, title: str = "Expense Breakdown", key: str = "spending_donut") -> None:
    """
    Render a donut chart of expense amounts by category.

    Parameters
    ----------
    df:
        DataFrame with columns ``category``, ``type``, ``total`` as returned
        by ``crud.get_spending_by_category``.
    title:
        Chart title string.
    key:
        Unique key passed to st.plotly_chart to force a full re-render when
        the selected period changes.
    """
    expense_df = df[df["type"] == "Expense"].copy() if not df.empty else pd.DataFrame()

    if expense_df.empty:
        st.info("No expense data for this period.")
        return

    fig = px.pie(
        expense_df,
        names="category",
        values="total",
        hole=0.45,
        title=title,
        color_discrete_sequence=px.colors.qualitative.Set3,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(showlegend=True, height=420, margin=dict(t=50, b=10))
    st.plotly_chart(fig, use_container_width=True, key=key)


def render_income_donut(df: pd.DataFrame, key: str = "income_donut") -> None:
    """
    Render a donut chart of income amounts by category.

    Parameters
    ----------
    df:
        DataFrame with columns ``category``, ``type``, ``total``.
    key:
        Unique key passed to st.plotly_chart to force a full re-render when
        the selected period changes.
    """
    income_df = df[df["type"] == "Income"].copy() if not df.empty else pd.DataFrame()

    if income_df.empty:
        st.info("No income data for this period.")
        return

    fig = px.pie(
        income_df,
        names="category",
        values="total",
        hole=0.45,
        title="Income Sources",
        color_discrete_sequence=px.colors.qualitative.Pastel,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(showlegend=True, height=420, margin=dict(t=50, b=10))
    st.plotly_chart(fig, use_container_width=True, key=key)


# ─── Trend Chart ──────────────────────────────────────────────────────────────

def render_trend_chart(trend_df: pd.DataFrame, key: str = "trend_chart") -> None:
    """
    Render a line chart of monthly Income / Expense / Savings over time.

    Parameters
    ----------
    trend_df:
        DataFrame with columns ``period``, ``type``, ``total`` as returned
        by ``crud.get_trend_data``.  The ``period`` column must be datetime.
    key:
        Unique key passed to st.plotly_chart to force a full re-render when
        the data changes.
    """
    if trend_df.empty:
        st.info("No trend data yet. Add transactions to see the trend chart.")
        return

    fig = px.line(
        trend_df,
        x="period",
        y="total",
        color="type",
        markers=True,
        title="Monthly Income vs Expenses Trend",
        labels={"period": "Month", "total": "Amount (Rp)", "type": "Type"},
        color_discrete_map=_TYPE_COLOURS,
    )
    fig.update_layout(
        xaxis_title="Month",
        yaxis_title="Amount (Rp)",
        hovermode="x unified",
        height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig, use_container_width=True, key=key)


# ─── Daily Bar Chart ──────────────────────────────────────────────────────────

def render_daily_bar_chart(transactions_df: pd.DataFrame, key: str = "daily_bar") -> None:
    """
    Render a bar chart of total daily expenses for the selected month.

    Parameters
    ----------
    transactions_df:
        DataFrame with columns ``date``, ``amount``, ``type`` as returned by
        ``crud.get_transactions``.
    key:
        Unique key passed to st.plotly_chart to force a full re-render when
        the selected period changes.
    """
    if transactions_df.empty:
        st.info("No transaction data available for the daily view.")
        return

    expense_df = transactions_df[transactions_df["type"] == "Expense"].copy()
    if expense_df.empty:
        st.info("No expense transactions to display in the daily overview.")
        return

    daily = expense_df.groupby("date")["amount"].sum().reset_index()
    fig = px.bar(
        daily,
        x="date",
        y="amount",
        title="Daily Expense Overview",
        labels={"date": "Date", "amount": "Total Expenses (Rp)"},
        color_discrete_sequence=["#E74C3C"],
    )
    fig.update_layout(height=350, xaxis_title="Date", yaxis_title="Amount (Rp)")
    st.plotly_chart(fig, use_container_width=True, key=key)


# ─── Budget Progress Bars ─────────────────────────────────────────────────────

def render_budget_progress(budget_df: pd.DataFrame) -> None:
    """
    Render budget vs. actual spending as labelled progress bars.

    Colour coding:
    * < 75 %  → normal (blue)
    * 75–90 % → warning (orange via st.warning label)
    * > 90 %  → danger (red via st.error label)

    Parameters
    ----------
    budget_df:
        DataFrame with columns ``category``, ``limit_amount``, ``actual``,
        ``remaining``, ``pct_used`` as returned by
        ``crud.get_budgets_with_actuals``.
    """
    if budget_df.empty:
        st.info("No budgets set for this period. Add budgets below.")
        return

    st.subheader("Budget vs Actual Spending")

    for _, row in budget_df.iterrows():
        pct: float = row["pct_used"]
        actual: float = row["actual"]
        limit: float = row["limit_amount"]
        remaining: float = row["remaining"]
        category: str = row["category"]

        # Colour-coded label
        if pct >= 90:
            label_fn = st.error
            icon = "🔴"
        elif pct >= 75:
            label_fn = st.warning
            icon = "🟡"
        else:
            label_fn = st.success
            icon = "🟢"

        label_fn(
            f"{icon} **{category}** — "
            f"Rp {actual:,.0f} spent of Rp {limit:,.0f} budget "
            f"({'Rp {:,.0f} over'.format(-remaining) if remaining < 0 else 'Rp {:,.0f} left'.format(remaining)})"
        )
        st.progress(float(pct / 100))
        st.write("")


# ─── Summary Bar (Income vs Expense vs Savings) ───────────────────────────────

def render_summary_bar(summary: dict[str, float], key: str = "summary_bar") -> None:
    """
    Render a single horizontal grouped bar comparing Income, Expense, and
    Savings for quick visual comparison.

    Parameters
    ----------
    summary:
        Mapping ``{"Income": float, "Expense": float, "Savings": float}``.
    key:
        Unique key passed to st.plotly_chart to force a full re-render when
        the selected period changes.
    """
    categories = list(summary.keys())
    values = list(summary.values())
    colours = [_TYPE_COLOURS.get(c, "#95A5A6") for c in categories]

    fig = go.Figure(
        go.Bar(
            x=categories,
            y=values,
            marker_color=colours,
            text=[f"Rp {v:,.0f}" for v in values],
            textposition="outside",
        )
    )
    fig.update_layout(
        title="Monthly Summary",
        yaxis_title="Amount (Rp)",
        height=350,
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True, key=key)
