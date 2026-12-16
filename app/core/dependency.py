import uuid
from app.models.super_admin import SuperAdmin
from datetime import datetime, timezone
from app.models.super_admin_login_challenge import SuperAdminLoginChallenge

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import settings
from app.database.connection import get_db
from app.models.user import User

security = HTTPBearer()

# This code will perform 3 opertations....
# 1. Extracts the JWT token from the request's Authorization header.
# 2. Validates the token, including its signature and expiration.
# 3. Finds the corresponding user in the database.


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token = credentials.credentials

        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise credentials_exception
        token_role = payload.get("role")
        token_purpose = payload.get("purpose")
        if token_purpose is not None or token_role not in ("customer", "admin"):
            raise credentials_exception

    except InvalidTokenError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()

    if user is None or user.is_deleted or not user.is_active or user.is_banned:
        raise credentials_exception
    return user
# for the admininstartor
def get_current_admin(current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have the permission to access this route.",
        )
    return current_user


# Super Admin authentication
def get_current_super_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate Super Admin credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token = credentials.credentials

        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        super_admin_id = payload.get("sub")
        role = payload.get("role")
        purpose = payload.get("purpose")

        # Reject temporary MFA challenge tokens
        if super_admin_id is None or role != "super_admin" or purpose is not None:
            raise credentials_exception

        super_admin_id = uuid.UUID(super_admin_id)

    except (InvalidTokenError, ValueError, TypeError):
        raise credentials_exception

    super_admin = db.query(SuperAdmin).filter(SuperAdmin.id == super_admin_id).first()

    if super_admin is None or not super_admin.is_active or super_admin.role != "super_admin":
        raise credentials_exception

    return super_admin


# Validate temporary Super Admin MFA challenge token
def get_super_admin_mfa_challenge(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired MFA challenge.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        super_admin_id = uuid.UUID(payload.get("sub"))
        challenge_id = uuid.UUID(payload.get("jti"))

        if (
            payload.get("role") != "super_admin"
            or payload.get("purpose") != "super_admin_mfa"
        ):
            raise credentials_exception

    except (InvalidTokenError, ValueError, TypeError, AttributeError):
        raise credentials_exception

    challenge = (
        db.query(SuperAdminLoginChallenge)
        .filter(
            SuperAdminLoginChallenge.id == challenge_id,
            SuperAdminLoginChallenge.super_admin_id == super_admin_id,
        )
        .with_for_update()
        .first()
    )

    if (
        not challenge
        or challenge.is_used
        or challenge.expires_at <= datetime.now(timezone.utc)
    ):
        raise credentials_exception

    super_admin = (
    db.query(SuperAdmin)
    .filter(SuperAdmin.id == super_admin_id)
    .with_for_update()
    .first()
    )

    if not super_admin or not super_admin.is_active or super_admin.role != "super_admin":
        raise credentials_exception

    return super_admin, challenge

# Allow both Admin and Super Admin to access shared admin routes
def get_current_admin_or_super_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token = credentials.credentials

        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        account_id = payload.get("sub")
        role = payload.get("role")
        purpose = payload.get("purpose")

        # Reject missing IDs, temporary MFA tokens, and unsupported roles
        if account_id is None or purpose is not None:
            raise credentials_exception

        account_id = uuid.UUID(account_id)

    except (InvalidTokenError, ValueError, TypeError, AttributeError):
        raise credentials_exception

    if role == "admin":
        admin = db.query(User).filter(User.id == account_id).first()

        if (
            admin is None
            or admin.is_deleted
            or not admin.is_active
            or admin.is_banned
            or admin.role != "admin"
        ):
            raise credentials_exception

        return admin

    elif role == "super_admin":
        super_admin = (
            db.query(SuperAdmin)
            .filter(SuperAdmin.id == account_id)
            .first()
        )

        if (
            super_admin is None
            or not super_admin.is_active
            or super_admin.role != "super_admin"
        ):
            raise credentials_exception

        return super_admin

    raise credentials_exception


# Allow Customer, Admin, and Super Admin to access shared authenticated account endpoints (e.g. /auth/me)
def get_current_account(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token = credentials.credentials

        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )

        account_id = payload.get("sub")
        role = payload.get("role")
        purpose = payload.get("purpose")

        # Reject missing IDs and temporary MFA challenge tokens
        if account_id is None or purpose is not None:
            raise credentials_exception

        account_id = uuid.UUID(account_id)

    except (InvalidTokenError, ValueError, TypeError, AttributeError):
        raise credentials_exception

    if role in ("customer", "admin"):
        user = db.query(User).filter(User.id == account_id).first()

        if (
            user is None
            or user.is_deleted
            or not user.is_active
            or user.is_banned
            or user.role != role
        ):
            raise credentials_exception

        return user

    elif role == "super_admin":
        super_admin = (
            db.query(SuperAdmin)
            .filter(SuperAdmin.id == account_id)
            .first()
        )

        if (
            super_admin is None
            or not super_admin.is_active
            or super_admin.role != "super_admin"
        ):
            raise credentials_exception

        return super_admin

    raise credentials_exception