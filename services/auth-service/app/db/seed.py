"""Development-only seed script for Auth Service."""

import os

from app.core.dependencies import db_manager
from app.core.security import hash_password
from app.models.auth import AuthUser, Base


def seed() -> None:
    Base.metadata.create_all(bind=db_manager.primary_engine)
    admin_email = os.getenv("DEV_ADMIN_EMAIL", "admin@example.com")
    admin_password = os.getenv("DEV_ADMIN_PASSWORD")
    if not admin_password:
        raise RuntimeError("Set DEV_ADMIN_PASSWORD in your environment before running dev seed.")

    db = db_manager.WriteSessionLocal()
    try:
        if not db.query(AuthUser).filter(AuthUser.email == admin_email).first():
            db.add(
                AuthUser(
                    email=admin_email,
                    password_hash=hash_password(admin_password),
                    role="admin",
                    is_active=True,
                )
            )
            db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
    print("Seeded auth_db dev admin user.")
