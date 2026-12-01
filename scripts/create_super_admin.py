
import getpass

from app.database.connection import SessionLocal
from app.models.super_admin import SuperAdmin
from app.core.security import hash_password


db = SessionLocal()

try:
    email = input("Enter Super Admin email: ").strip().lower()
    full_name = input("Enter Super Admin full name: ").strip()

    if not email:
        raise ValueError("Email is required.")

    if not full_name:
        raise ValueError("Full name is required.")

    existing_admin = db.query(SuperAdmin).filter(
        SuperAdmin.email == email
    ).first()

    if existing_admin:
        raise ValueError("A Super Admin with this email already exists.")

    password = getpass.getpass("Enter password: ")
    confirm_password = getpass.getpass("Confirm password: ")

    if password != confirm_password:
        raise ValueError("Passwords do not match.")

    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")

    super_admin = SuperAdmin(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role="super_admin",
        is_active=True,
        is_totp_enabled=False,
    )

    db.add(super_admin)
    db.commit()

    print("Super Admin account created successfully.")

except Exception:
    db.rollback()
    raise

finally:
    db.close()
