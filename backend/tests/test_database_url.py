from app.database_url import normalize_database_url


def test_supabase_postgres_urls_select_psycopg_and_require_tls():
    assert normalize_database_url("postgres://u:p@db.example.test:5432/app") == (
        "postgresql+psycopg://u:p@db.example.test:5432/app?sslmode=require"
    )
    assert normalize_database_url("postgresql://u:p@pool.example.test:5432/app?sslmode=verify-full") == (
        "postgresql+psycopg://u:p@pool.example.test:5432/app?sslmode=verify-full"
    )


def test_sqlite_url_remains_unchanged():
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"
