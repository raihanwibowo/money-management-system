"""
crud.py
-------
All Create / Read / Update / Delete operations.  Every function receives an
explicit SQLAlchemy Session so callers control transaction boundaries.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

import pandas as pd
from sqlalchemy import extract, func
from sqlalchemy.orm import Session

from database import Budget, Category, Transaction


# ─── Categories ───────────────────────────────────────────────────────────────

def get_all_categories(session: Session) -> list[Category]:
    """Return all categories ordered by type then name."""
    return (
        session.query(Category)
        .order_by(Category.type, Category.name)
        .all()
    )


def get_categories_by_type(session: Session, type_: str) -> list[Category]:
    """Return categories matching the given type (Income / Expense / Savings)."""
    return (
        session.query(Category)
        .filter(Category.type == type_)
        .order_by(Category.name)
        .all()
    )


def create_category(session: Session, name: str, type_: str) -> Category:
    """Insert a new category and return the persisted object."""
    category = Category(name=name.strip(), type=type_)
    session.add(category)
    session.commit()
    session.refresh(category)
    return category


# ─── Transactions ─────────────────────────────────────────────────────────────

def create_transaction(
    session: Session,
    date: date,
    amount: float,
    category_id: int,
    description: Optional[str] = None,
) -> Transaction:
    """Insert a new transaction and return the persisted object."""
    tx = Transaction(
        date=date,
        amount=amount,
        category_id=category_id,
        description=description,
    )
    session.add(tx)
    session.commit()
    session.refresh(tx)
    return tx


def get_transactions(
    session: Session,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[int] = None,
    limit: int = 1000,
) -> pd.DataFrame:
    """
    Query transactions with optional date range and category filters.

    Returns a DataFrame with columns:
    id, date, amount, description, category, type
    """
    query = (
        session.query(
            Transaction.id,
            Transaction.date,
            Transaction.amount,
            Transaction.description,
            Category.name.label("category"),
            Category.type.label("type"),
        )
        .join(Category, Transaction.category_id == Category.id)
    )

    if start_date:
        query = query.filter(Transaction.date >= start_date)
    if end_date:
        query = query.filter(Transaction.date <= end_date)
    if category_id:
        query = query.filter(Transaction.category_id == category_id)

    query = query.order_by(Transaction.date.desc()).limit(limit)
    rows = query.all()

    if not rows:
        return pd.DataFrame(
            columns=["id", "date", "amount", "description", "category", "type"]
        )

    return pd.DataFrame(rows, columns=["id", "date", "amount", "description", "category", "type"])


def update_transaction(
    session: Session,
    transaction_id: int,
    date: Optional[date] = None,
    amount: Optional[float] = None,
    category_id: Optional[int] = None,
    description: Optional[str] = None,
) -> Optional[Transaction]:
    """
    Partially update an existing transaction.

    Returns the updated object, or None if the ID does not exist.
    """
    tx = session.query(Transaction).filter(Transaction.id == transaction_id).first()
    if tx is None:
        return None

    if date is not None:
        tx.date = date
    if amount is not None:
        tx.amount = amount
    if category_id is not None:
        tx.category_id = category_id
    if description is not None:
        tx.description = description

    session.commit()
    session.refresh(tx)
    return tx


def delete_transaction(session: Session, transaction_id: int) -> bool:
    """
    Delete a transaction by primary key.

    Returns True if a row was deleted, False if the ID did not exist.
    """
    tx = session.query(Transaction).filter(Transaction.id == transaction_id).first()
    if tx is None:
        return False
    session.delete(tx)
    session.commit()
    return True


# ─── Analytics ────────────────────────────────────────────────────────────────

def get_monthly_summary(session: Session, year: int, month: int) -> dict[str, float]:
    """
    Return total amounts grouped by category type for a single month.

    Example return value::

        {"Income": 5000.0, "Expense": 2300.0, "Savings": 500.0}
    """
    rows = (
        session.query(
            Category.type,
            func.sum(Transaction.amount).label("total"),
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            extract("year", Transaction.date) == year,
            extract("month", Transaction.date) == month,
        )
        .group_by(Category.type)
        .all()
    )

    summary: dict[str, float] = {"Income": 0.0, "Expense": 0.0, "Savings": 0.0}
    for type_, total in rows:
        summary[type_] = float(total or 0.0)
    return summary


def get_spending_by_category(
    session: Session, year: int, month: int
) -> pd.DataFrame:
    """
    Return per-category totals for a given month.

    Columns: category, type, total
    """
    rows = (
        session.query(
            Category.name.label("category"),
            Category.type.label("type"),
            func.sum(Transaction.amount).label("total"),
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            extract("year", Transaction.date) == year,
            extract("month", Transaction.date) == month,
        )
        .group_by(Category.name, Category.type)
        .all()
    )

    if not rows:
        return pd.DataFrame(columns=["category", "type", "total"])

    return pd.DataFrame(rows, columns=["category", "type", "total"])


def get_trend_data(session: Session) -> pd.DataFrame:
    """
    Return monthly income / expense / savings totals across all recorded data.

    Columns: year, month, type, total, period (datetime)
    """
    year_expr = extract("year", Transaction.date).label("year")
    month_expr = extract("month", Transaction.date).label("month")

    rows = (
        session.query(
            year_expr,
            month_expr,
            Category.type.label("type"),
            func.sum(Transaction.amount).label("total"),
        )
        .join(Category, Transaction.category_id == Category.id)
        .group_by(year_expr, month_expr, Category.type)
        .order_by(year_expr, month_expr)
        .all()
    )

    if not rows:
        return pd.DataFrame(columns=["year", "month", "type", "total", "period"])

    df = pd.DataFrame(rows, columns=["year", "month", "type", "total"])
    df["period"] = pd.to_datetime(
        df[["year", "month"]].rename(columns={"year": "year", "month": "month"}).assign(day=1)
    )
    return df


# ─── Budgets ──────────────────────────────────────────────────────────────────

def get_budget(
    session: Session, category_id: int, month: int, year: int
) -> Optional[Budget]:
    """Return the Budget record for a category/month/year, or None."""
    return (
        session.query(Budget)
        .filter(
            Budget.category_id == category_id,
            Budget.month == month,
            Budget.year == year,
        )
        .first()
    )


def upsert_budget(
    session: Session,
    category_id: int,
    month: int,
    year: int,
    limit_amount: float,
) -> Budget:
    """Create a budget or update its limit if it already exists."""
    budget = get_budget(session, category_id, month, year)
    if budget:
        budget.limit_amount = limit_amount
    else:
        budget = Budget(
            category_id=category_id,
            month=month,
            year=year,
            limit_amount=limit_amount,
        )
        session.add(budget)
    session.commit()
    session.refresh(budget)
    return budget


def get_budgets_with_actuals(
    session: Session, month: int, year: int
) -> pd.DataFrame:
    """
    Return all budgets for a given month paired with actual spending.

    Columns: id, category, type, limit_amount, actual, remaining, pct_used
    """
    budgets = (
        session.query(
            Budget.id,
            Category.name.label("category"),
            Category.type.label("type"),
            Budget.limit_amount,
            Budget.category_id,
        )
        .join(Category, Budget.category_id == Category.id)
        .filter(Budget.month == month, Budget.year == year)
        .all()
    )

    if not budgets:
        return pd.DataFrame(
            columns=["id", "category", "type", "limit_amount", "actual", "remaining", "pct_used"]
        )

    records = []
    for b in budgets:
        actual: float = float(
            session.query(func.sum(Transaction.amount))
            .filter(
                Transaction.category_id == b.category_id,
                extract("month", Transaction.date) == month,
                extract("year", Transaction.date) == year,
            )
            .scalar()
            or 0.0
        )
        remaining = b.limit_amount - actual
        pct_used = min((actual / b.limit_amount * 100) if b.limit_amount > 0 else 0.0, 100.0)
        records.append(
            {
                "id": b.id,
                "category": b.category,
                "type": b.type,
                "limit_amount": b.limit_amount,
                "actual": actual,
                "remaining": remaining,
                "pct_used": pct_used,
            }
        )

    return pd.DataFrame(records)
