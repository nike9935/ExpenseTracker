"""Normalize hosted PostgreSQL URLs for SQLAlchemy + psycopg 3."""


def normalize_database_url(value: str) -> str:
    if value.startswith("postgres://"):
        value = "postgresql+psycopg://" + value[len("postgres://") :]
    elif value.startswith("postgresql://"):
        value = "postgresql+psycopg://" + value[len("postgresql://") :]

    if value.startswith("postgresql+psycopg://") and "sslmode=" not in value:
        value += "&" if "?" in value else "?"
        value += "sslmode=require"
    return value
