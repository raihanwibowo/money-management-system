"""
database.py
-----------
Manages the SQLAlchemy engine, ORM models, schema creation, and DB session
factory.  The engine is cached via @st.cache_resource so that a single
connection pool is reused across all Streamlit reruns.
"""

import os
from datetime import date, datetime

import streamlit as st
from sqlalchemy import (
    Column,
    DateTime,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import Session, declarative_base, sessionmaker

# ─── Connection URL ───────────────────────────────────────────────────────────
# Inside Docker Compose the hostname is the *service name* defined in
# docker-compose.yml (i.e. "db"), not "localhost".
DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres123@localhost:5432/money_management",
)

Base = declarative_base()


# ─── ORM Models ───────────────────────────────────────────────────────────────

class Category(Base):
    """Lookup table for transaction categories (Income / Expense / Savings)."""

    __tablename__ = "categories"

    id: int = Column(Integer, primary_key=True, index=True)
    name: str = Column(String(120), nullable=False, unique=True)
    type: str = Column(String(20), nullable=False)  # "Income" | "Expense" | "Savings"
    created_at: datetime = Column(DateTime, default=datetime.utcnow)


class Transaction(Base):
    """Individual financial transaction record."""

    __tablename__ = "transactions"

    id: int = Column(Integer, primary_key=True, index=True)
    date: date = Column(Date, nullable=False, default=date.today)
    amount: float = Column(Float, nullable=False)
    category_id: int = Column(Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)
    description: str = Column(String(255), nullable=True)
    created_at: datetime = Column(DateTime, default=datetime.utcnow)


class Budget(Base):
    """Monthly spending limit for a category."""

    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("category_id", "month", "year", name="uq_budget_cat_month_year"),
    )

    id: int = Column(Integer, primary_key=True, index=True)
    category_id: int = Column(Integer, ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    month: int = Column(Integer, nullable=False)
    year: int = Column(Integer, nullable=False)
    limit_amount: float = Column(Float, nullable=False)
    created_at: datetime = Column(DateTime, default=datetime.utcnow)


# ─── Engine & Session Factory ─────────────────────────────────────────────────

@st.cache_resource
def get_engine():
    """
    Create and cache the SQLAlchemy engine.

    Using @st.cache_resource ensures a single connection pool is shared
    across all Streamlit reruns / concurrent users, instead of opening a
    new connection on every script execution.
    """
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    Base.metadata.create_all(bind=engine)
    _seed_default_categories(engine)
    return engine


def get_session() -> Session:
    """Return a new database session bound to the cached engine."""
    engine = get_engine()
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionLocal()


# ─── Seed Data ────────────────────────────────────────────────────────────────

_DEFAULT_CATEGORIES: list[dict] = [
    # Income
    {"name": "Salary", "type": "Income"},
    {"name": "Freelance", "type": "Income"},
    {"name": "Investment Returns", "type": "Income"},
    {"name": "Other Income", "type": "Income"},
    # Expense
    {"name": "Food & Dining", "type": "Expense"},
    {"name": "Transportation", "type": "Expense"},
    {"name": "Housing & Rent", "type": "Expense"},
    {"name": "Healthcare", "type": "Expense"},
    {"name": "Entertainment", "type": "Expense"},
    {"name": "Shopping", "type": "Expense"},
    {"name": "Utilities", "type": "Expense"},
    {"name": "Education", "type": "Expense"},
    # Savings
    {"name": "Emergency Fund", "type": "Savings"},
    {"name": "Retirement Fund", "type": "Savings"},
    {"name": "Investment", "type": "Savings"},
]


def _seed_default_categories(engine) -> None:
    """
    Populate default categories on first startup.

    Only runs when the categories table is completely empty so it is safe
    to call on every container boot.
    """
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        if session.query(Category).count() == 0:
            defaults = [Category(**cat) for cat in _DEFAULT_CATEGORIES]
            session.add_all(defaults)
            session.commit()
    finally:
        session.close()
