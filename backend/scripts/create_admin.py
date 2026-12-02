"""Create or promote the explicitly configured first super administrator."""

import os
from getpass import getpass

from sqlalchemy import select

from app.main import SessionLocal, User, password_hash


def main() -> None:
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    if not email:
        email = input("Administrator email: ").strip().lower()
    if not email:
        raise SystemExit("Administrator email is required.")

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            password = os.environ.get("ADMIN_PASSWORD") or getpass("New administrator password (input hidden): ")
            if len(password) < 14:
                raise SystemExit("The new administrator password must be at least 14 characters.")
            user = User(email=email, password=password_hash.hash(password))
            session.add(user)
        user.is_admin = True
        user.role = "super_admin"
        session.commit()
    print(f"Super administrator is ready: {email}")


if __name__ == "__main__":
    main()
