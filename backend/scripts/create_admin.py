"""Create or promote the explicitly configured first super administrator."""

import os

from sqlalchemy import select

from app.main import SessionLocal, User, password_hash


def main() -> None:
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not email or not password:
        raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD in the environment before running.")
    if len(password) < 14:
        raise SystemExit("ADMIN_PASSWORD must be at least 14 characters.")

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, password=password_hash.hash(password))
            session.add(user)
        user.is_admin = True
        user.role = "super_admin"
        session.commit()
    print(f"Super administrator is ready: {email}")


if __name__ == "__main__":
    main()
