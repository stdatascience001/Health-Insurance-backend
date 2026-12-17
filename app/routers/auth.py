# import hmac
import uuid
from uuid import UUID
from typing import Union
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import func
from datetime import datetime, timezone
# from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

# from app.core.config import settings
# from app.core.microsoft_auth import (
#     get_microsoft_login_url,
#     get_microsoft_user_token,
#     get_microsoft_user_profile,
#     generate_oauth_state,
#     verify_oauth_state,
# )
from app.core.totp import generate_totp_qr_code, generate_totp_secret, verify_totp_code
from app.models.super_admin import SuperAdmin
from app.schemas.super_admin_auth import (
    SuperAdminMFASetupVerifyRequest,
    SuperAdminLoginChallengeResponse,
    SuperAdminLoginRequest,
    SuperAdminLoginResponse,
    SuperAdminMFAVerifyRequest,
)

from app.database.connection import get_db
from app.models.user import User
from app.models.customer import Customer
from app.schemas.auth import RegisterRequest, RegisterResponse
from app.schemas.customer import CustomerUpdate
from app.core.security import hash_password
from app.schemas.auth import LoginRequest, LoginResponse, GoogleLoginRequest
from app.core.security import verify_password, create_access_token
from app.core.dependency import (
    get_current_user,
    get_current_account,
    get_current_admin,
    get_super_admin_mfa_challenge,
)

from app.core.dependency import get_current_admin_or_super_admin
from app.models.super_admin_login_challenge import SuperAdminLoginChallenge
from app.core.security import create_mfa_challenge_token

from app.core.google_auth import verify_google_token
from app.service.login_activity_services import log_login_activity

from app.service.rate_limit_service import (
    check_login_lockout,
    record_failed_login,
    reset_login_attempts,
)
from app.models.ban_accounts import AccountSecurityAction
from app.schemas.ban_account_schema import (
    AccountBanRequest,
    AccountSecurityActionResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


# 1. Register Endpoint-----------------
@router.post(
    "/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED
)
def register_user(data: RegisterRequest, db: Session = Depends(get_db)):
    email = str(data.email).strip().lower()

    # Check whether the email already exists
    existing_user = db.query(User).filter(User.email == email).first()
    exisiting_customer = db.query(Customer).filter(Customer.email == email).first()

    if exisiting_customer or existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered."
        )
    # Hash the password before saving it
    hashed_password = hash_password(data.password)

    try:
        # Create the new user account if the user doesn't exists
        new_user = User(email=email, password_hash=hashed_password, role="customer")
        db.add(new_user)

        # Save the user temporarily to generate its ID
        db.flush()

        # Create the customer profile and link it to the user...
        new_customer = Customer(
            user_id=new_user.id, full_name=data.full_name, email=email, phone=data.phone
        )
        db.add(new_customer)

        # Save both records togeather
        db.commit()
        db.refresh(new_customer)

        return RegisterResponse(
            message="Registeration Successfull.", customer_id=str(new_customer.id)
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered."
        )
    except Exception:
        db.rollback()
        raise


# 2. Login Endpoint
# Unified Login Endpoint: Customer, Admin, and Super Admin
@router.post(
    "/login",
    response_model=Union[SuperAdminLoginChallengeResponse, LoginResponse],
)
def login_user(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = str(data.email).strip().lower()
    remaining_seconds = check_login_lockout(email, request)

    if remaining_seconds > 0:
        remaining_minutes = (remaining_seconds + 59) // 60

        log_login_activity(
            db=db,
            email=email,
            auth_method="password",
            status="failed",
            request=request,
            failure_reason="Too many incorrect attempts (rate-limited lockout)",
            is_suspicious=True,
            suspicious_reason="Login attempt during active lockout",
        )

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many incorrect attempts. Try again in {remaining_minutes} minute(s).",
            headers={"Retry-After": str(remaining_seconds)},
        )

    # 1. Check whether the email belongs to a Super Admin
    super_admin = (
        db.query(SuperAdmin)
        .filter(func.lower(func.trim(SuperAdmin.email)) == email)
        .first()
    )

    if super_admin:
        if not super_admin.is_active:
            log_login_activity(
                db=db,
                email=email,
                auth_method="password",
                status="failed",
                request=request,
                super_admin_id=super_admin.id,
                failure_reason="Super Admin account is inactive",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This Super Admin account is inactive.",
            )

        if not verify_password(data.password, super_admin.password_hash):
            lockout_minutes = record_failed_login(email, request)

            log_login_activity(
                db=db,
                email=email,
                auth_method="password",
                status="failed",
                request=request,
                super_admin_id=super_admin.id,
                failure_reason="Invalid Password",
                is_suspicious=bool(lockout_minutes),
                suspicious_reason=(
                    "Repeated failed login attempts" if lockout_minutes else None
                ),
            )
            if lockout_minutes:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many incorrect attempts. Login blocked for {lockout_minutes} minutes.",
                    headers={"Retry-After": str(lockout_minutes * 60)},
                )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        # Password verified successfully. Reset failed login attempts.
        reset_login_attempts(email, request)

        log_login_activity(
            db=db,
            email=email,
            auth_method="password",
            status="success",
            request=request,
            super_admin_id=super_admin.id,
        )

        # 2. Create the MFA challenge
        challenge_id = uuid.uuid4()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

        challenge = SuperAdminLoginChallenge(
            id=challenge_id,
            super_admin_id=super_admin.id,
            expires_at=expires_at,
        )

        try:
            db.add(challenge)
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to create MFA login challenge.",
            )

        # 3. Generate the temporary challenge token
        challenge_token = create_mfa_challenge_token(
            super_admin_id=str(super_admin.id),
            challenge_id=str(challenge_id),
        )

        return SuperAdminLoginChallengeResponse(
            message=(
                "Authenticator setup is required."
                if not super_admin.is_totp_enabled
                else "Password verified. Enter your Authenticator code."
            ),
            challenge_token=challenge_token,
            available_methods=["authenticator"],
            setup_required=not super_admin.is_totp_enabled,
        )

    # 4. If not a Super Admin, check Customer/Admin credentials
    user = db.query(User).filter(User.email == email).first()
    if user and user.is_banned:
        log_login_activity(
            db=db,
            email=email,
            auth_method="password",
            status="failed",
            request=request,
            user_id=user.id,
            failure_reason="Account is banned",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been banned. Please contact support.",
        )

    if not user or user.is_deleted or not user.is_active or not user.password_hash:
        lockout_minutes = record_failed_login(email, request)
        if not user:
            failure_reason = "Invalid email or password"
        elif user.is_deleted:
            failure_reason = "Account is deleted"
        elif not user.is_active:
            failure_reason = "Account is inactive"
        else:
            failure_reason = "Password login not configured for this account"

        log_login_activity(
            db=db,
            email=email,
            auth_method="password",
            status="failed",
            request=request,
            user_id=user.id if user else None,
            failure_reason=failure_reason,
            is_suspicious=bool(lockout_minutes),
            suspicious_reason=(
                "Repeated failed login attempts" if lockout_minutes else None
            ),
        )
        # If the email is also wrong then failed attempt recorded
        if lockout_minutes > 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many incorrect attempts. Login blocked for {lockout_minutes} minutes.",
                headers={"Retry-After": str(lockout_minutes * 60)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    
    if not verify_password(data.password, user.password_hash):
        lockout_minutes = record_failed_login(email, request)

        log_login_activity(
            db=db,
            email=email,
            auth_method="password",
            status="failed",
            request=request,
            user_id=user.id,
            failure_reason="Invalid Password",
            is_suspicious=bool(lockout_minutes),
            suspicious_reason=(
                "Repeated failed login attempts" if lockout_minutes else None
            ),
        )

        if lockout_minutes:
            raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many incorrect attempts. Login blocked for {lockout_minutes} minutes.",
            headers={"Retry-After": str(lockout_minutes * 60)},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    reset_login_attempts(email, request)

    log_login_activity(
        db=db,
        email=email,
        auth_method="password",
        status="success",
        request=request,
        user_id=user.id,
    )

    # 5. Generate the normal access token
    access_token = create_access_token(
        user_id=user.id,
        role=user.role,
    )

    return LoginResponse(access_token=access_token)


# Google login Endpoint
@router.post("/google", response_model=LoginResponse)
def google_login(
    data: GoogleLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    # 1. Verify the google id token
    google_info = verify_google_token(data.credential)

    if not google_info:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid google authentication token.",
        )

    # 2. Extract google account information
    google_subject = google_info.get("sub")
    email = google_info.get("email", "").strip().lower()
    full_name = google_info.get("name")
    email_verified = google_info.get("email_verified", False)

    if not google_subject or not email or not email_verified:
        if email:
            log_login_activity(
                db=db,
                email=email,
                auth_method="google",
                status="failed",
                request=request,
                failure_reason="Google account information is incomplete or unverified",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account information is incomplete or unverified.",
        )

    # 3. Check whether this Google account already exists
    user = db.query(User).filter(User.google_sub == google_subject).first()
    if user:
        # Verify that the Google email matches the linked account
        if user.email.strip().lower() != email:
            log_login_activity(
                db=db,
                email=email,
                auth_method="google",
                status="failed",
                request=request,
                user_id=user.id,
                failure_reason="Google account information does not match",
            )
            raise HTTPException(
                status=status.HTTP_403_FORBIDDEN,
                detail="Google account information doesn't match.",
            )
        if user.is_banned:
            log_login_activity(
                db=db,
                email=email,
                auth_method="google",
                status="failed",
                request=request,
                user_id=user.id,
                failure_reason="Account is banned",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account has been banned. Please Contact support.",
            )

        if user.is_deleted or not user.is_active:
            log_login_activity(
                db=db,
                email=email,
                auth_method="google",
                status="failed",
                request=request,
                user_id=user.id,
                failure_reason="Account is deleted" if user.is_deleted else "Account is inactive",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account is inactive.",
            )

        if user.role != "customer":
            log_login_activity(
                db=db,
                email=email,
                auth_method="google",
                status="failed",
                request=request,
                user_id=user.id,
                failure_reason="Google login is available only for customer accounts",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Google login is available only for customer accounts.",
            )

        if not user.customer or user.customer.is_deleted:
            log_login_activity(
                db=db,
                email=email,
                auth_method="google",
                status="failed",
                request=request,
                user_id=user.id,
                failure_reason="Customer profile not found or inactive",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Customer profile not found or inactive.",
            )

    else:
        # 4. Check whether an account with this email already exists
        existing_user = db.query(User).filter(User.email == email).first()

        if existing_user:
            if existing_user.is_banned:
                log_login_activity(
                    db=db,
                    email=email,
                    auth_method="google",
                    status="failed",
                    request=request,
                    user_id=existing_user.id,
                    failure_reason="Account is banned",
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your account has been banned. Please contact support.",
                )

            # Check whether the existing account is active
            if existing_user.is_deleted or not existing_user.is_active:
                log_login_activity(
                    db=db,
                    email=email,
                    auth_method="google",
                    status="failed",
                    request=request,
                    user_id=existing_user.id,
                    failure_reason="Account is deleted" if existing_user.is_deleted else "Account is inactive",
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This account is inactive.",
                )

            # Google login is only for customers
            if existing_user.role != "customer":
                log_login_activity(
                    db=db,
                    email=email,
                    auth_method="google",
                    status="failed",
                    request=request,
                    user_id=existing_user.id,
                    failure_reason="Google login is available only for customer accounts",
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Google login is available only for customer accounts.",
                )

            if not existing_user.customer or existing_user.customer.is_deleted:
                log_login_activity(
                    db=db,
                    email=email,
                    auth_method="google",
                    status="failed",
                    request=request,
                    user_id=existing_user.id,
                    failure_reason="Customer profile not found or inactive",
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Customer profile not found or inactive.",
                )

            # Link Google account to the existing user
            existing_user.google_sub = google_subject

            db.commit()
            db.refresh(existing_user)

            user = existing_user

        else:
            # 5. Check whether a customer record already exists
            existing_customer = (
                db.query(Customer).filter(Customer.email == email).first()
            )
            # 6. Create a new customer account
            new_user = User(
                email=email,
                google_sub=google_subject,
                password_hash=None,
                role="customer",
            )
            try:
                db.add(new_user)
                db.flush()

                if existing_customer:
                    # Connect the existing customer profile to the new user
                    existing_customer.user_id = new_user.id
                    existing_customer.full_name = (
                        existing_customer.full_name or full_name or email.split("@")[0]
                    )

                else:
                    # Create a new customer profile
                    new_customer = Customer(
                        user_id=new_user.id,
                        full_name=full_name or email.split("@")[0],
                        email=email,
                        phone=None,
                    )

                    db.add(new_customer)

                db.commit()
                db.refresh(new_user)

                user = new_user

            except IntegrityError:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this Google account or email already exists.",
                )

            except Exception:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Unable to create Google customer account.",
                )

    # 6. Generate JWT access token
    log_login_activity(
        db=db,
        email=email,
        auth_method="google",
        status="success",
        request=request,
        user_id=user.id,
    )

    access_token = create_access_token(
        user_id=user.id,
        role=user.role,
    )

    return LoginResponse(access_token=access_token)


# For the current logged in user...
@router.get("/me")
def get_my_account(
    current_account: Union[User, SuperAdmin] = Depends(get_current_account),
):
    if isinstance(current_account, SuperAdmin):
        return {
            "id": str(current_account.id),
            "email": current_account.email,
            "role": current_account.role,
            "customer": None,
        }

    customer_info = None
    if current_account.customer and not current_account.customer.is_deleted:
        customer_info = {
            "id": str(current_account.customer.id),
            "full_name": current_account.customer.full_name,
            "email": current_account.customer.email,
            "phone": current_account.customer.phone,
            "created_at": (
                current_account.customer.created_at.isoformat()
                if current_account.customer.created_at
                else None
            ),
        }
    return {
        "id": str(current_account.id),
        "email": current_account.email,
        "role": current_account.role,
        "customer": customer_info,
    }


# Microsoft Login Endpoint...
# @router.get("/microsoft/login")
# def microsoft_login(response: Response):

#     state = generate_oauth_state()
#     login_url = get_microsoft_login_url(state)

#     response = RedirectResponse(url=login_url)
#     response.set_cookie(
#         key="microsoft_oauth_state",
#         value=state,
#         httponly=True,
#         secure=False,  # Set True in production with HTTPS
#         samesite="lax",
#         max_age=600,
#     )
#     return {"authorization_url": login_url}


# Update profile for logged in user (customer self-service)
@router.patch("/me")
def update_my_profile(
    data: CustomerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.customer or current_user.customer.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer profile not found."
        )

    if data.full_name is not None and data.full_name.strip():
        current_user.customer.full_name = data.full_name.strip()
    if data.phone is not None:
        clean_phone = data.phone.strip()
        current_user.customer.phone = clean_phone if clean_phone else None

    db.commit()
    db.refresh(current_user.customer)

    return {
        "message": "Profile updated successfully.",
        "customer": {
            "id": str(current_user.customer.id),
            "full_name": current_user.customer.full_name,
            "email": current_user.customer.email,
            "phone": current_user.customer.phone,
            "created_at": (
                current_user.customer.created_at.isoformat()
                if current_user.customer.created_at
                else None
            ),
        },
    }


# For the admin role
@router.get("/admin")
def admin_test(admin: User = Depends(get_current_admin)):
    return {
        "message": "Welcome Admin!",
        "id": str(admin.id),
        "email": admin.email,
        "role": admin.role,
    }


# For the admin through microsoft login
# @router.get("/microsoft/callback", response_model=LoginResponse)
# def microsoft_callback(
#     request: Request,
#     response: Response,
#     code: str | None = None,
#     state: str | None = None,
#     error: str | None = None,
#     db: Session = Depends(get_db),
# ):
#     # 1. Validate OAuth state
#     stored_state = request.cookies.get("microsoft_oauth_state")

#     if (
#         not state
#         or not stored_state
#         or not hmac.compare_digest(state, stored_state)
#         or not verify_oauth_state(state)
#     ):
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="Invalid or expired Microsoft authentication state.",
#         )

#     # Clear OAuth state cookie after successful validation
#     response.delete_cookie(
#         key="microsoft_oauth_state",
#         httponly=True,
#         secure=False,
#         samesite="lax",
#     )

#     if error:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Microsoft authentication was unsuccessful.",
#         )

#     if not code:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="Authorization code is missing.",
#         )

#     # 2. Exchange authorization code for Microsoft tokens
#     try:
#         token_result = get_microsoft_user_token(code)
#     except ValueError:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Microsoft authentication failed.",
#         )

#     access_token = token_result.get("access_token")

#     if not access_token:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Unable to retrieve Microsoft access token.",
#         )

#     # 3. Retrieve Microsoft profile through Graph API
#     try:
#         microsoft_profile = get_microsoft_user_profile(access_token)
#     except ValueError:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Unable to retrieve Microsoft profile.",
#         )

#     microsoft_user_id = microsoft_profile.get("id")

#     microsoft_email = microsoft_profile.get("mail") or microsoft_profile.get(
#         "userPrincipalName"
#     )

#     full_name = microsoft_profile.get("displayName")

#     if not microsoft_user_id or not microsoft_email:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Incomplete Microsoft profile information.",
#         )

#     microsoft_email = microsoft_email.strip().lower()

#     # 4. Check whether this Microsoft account already exists
#     super_admin = (
#         db.query(SuperAdmin)
#         .filter(SuperAdmin.microsoft_user_id == microsoft_user_id)
#         .first()
#     )

#     if super_admin:
#         # Check whether the Super Admin account is active
#         if not super_admin.is_active:
#             raise HTTPException(
#                 status_code=status.HTTP_403_FORBIDDEN,
#                 detail="This Super Admin account is inactive.",
#             )
#         if super_admin.email.strip().lower() != microsoft_email:
#             raise HTTPException(
#                 status_code=status.HTTP_403_FORBIDDEN,
#                 detail="Microsoft account information does not match.",
#             )
#     else:
#         # 5. Bootstrap the first Super Admin
#         existing_super_admin = db.query(SuperAdmin).first()

#         authorized_email = settings.MICROSOFT_ADMIN_EMAIL.strip().lower()

#         if existing_super_admin:
#             raise HTTPException(
#                 status_code=status.HTTP_403_FORBIDDEN,
#                 detail="This Microsoft account is not registered as a Super Admin.",
#             )

#         if microsoft_email != authorized_email:
#             raise HTTPException(
#                 status_code=status.HTTP_403_FORBIDDEN,
#                 detail="This Microsoft account is not authorized as a Super Admin.",
#             )

#         super_admin = SuperAdmin(
#             full_name=full_name or microsoft_email,
#             email=microsoft_email,
#             microsoft_user_id=microsoft_user_id,
#             role="super_admin",
#             is_active=True,
#         )

#         db.add(super_admin)

#         try:
#             db.commit()
#             db.refresh(super_admin)

#         except IntegrityError:
#             db.rollback()
#             raise HTTPException(
#                 status_code=status.HTTP_409_CONFLICT,
#                 detail="Super Admin account already exists.",
#             )

#         except Exception:
#             db.rollback()
#             raise HTTPException(
#                 status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#                 detail="Unable to create Super Admin account.",
#             )

#     # 6. Generate JWT using database ID and database role
#     access_token = create_access_token(
#         user_id=str(super_admin.id),
#         role=super_admin.role,
#     )

#     return LoginResponse(access_token=access_token)


# Super Admin: Set up Microsoft Authenticator


# Super Admin: Generate Authenticator QR code
@router.post("/super-admin/mfa/setup")
def setup_super_admin_mfa(
    db: Session = Depends(get_db),
    challenge_data=Depends(get_super_admin_mfa_challenge),
):
    current_admin, challenge = challenge_data

    if current_admin.is_totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Authenticator MFA is already enabled.",
        )

    if not current_admin.totp_secret:
        current_admin.totp_secret = generate_totp_secret()

    secret = current_admin.totp_secret

    qr_code = generate_totp_qr_code(
        email=current_admin.email,
        secret=secret,
    )

    db.commit()

    return {
        "message": "Scan this QR code using Microsoft Authenticator.",
        "qr_code": qr_code,
    }


# Super Admin: Verify and activate Authenticator
@router.post("/super-admin/mfa/verify-setup")
def verify_super_admin_mfa_setup(
    data: SuperAdminMFASetupVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
    challenge_data=Depends(get_super_admin_mfa_challenge),
):
    current_admin, challenge = challenge_data

    if current_admin.is_totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Authenticator MFA is already enabled.",
        )

    if not current_admin.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authenticator setup has not been initiated.",
        )

    if challenge.attempts >= 5:
        challenge.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum verification attempts exceeded. Please log in again.",
        )
    verified_counter = verify_totp_code(
        current_admin.totp_secret,
        data.code,
        current_admin.last_totp_counter,
    )
    if verified_counter is None:
        challenge.attempts += 1

        if challenge.attempts >= 5:
            challenge.is_used = True

        db.commit()
        log_login_activity(
            db=db,
            email=current_admin.email,
            auth_method="authenticator",
            status="failed",
            request=request,
            super_admin_id=current_admin.id,
            failure_reason="Invalid authenticator setup verification code",
            is_suspicious=challenge.attempts >= 3,
            suspicious_reason=(
                "Repeated failed MFA setup verification attempts"
                if challenge.attempts >= 3
                else None
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or already used authenticator verification code.",
        )
    current_admin.last_totp_counter = verified_counter
    current_admin.is_totp_enabled = True
    challenge.is_used = True

    db.commit()
    db.refresh(current_admin)

    log_login_activity(
        db=db,
        email=current_admin.email,
        auth_method="authenticator",
        status="success",
        request=request,
        super_admin_id=current_admin.id,
    )

    access_token = create_access_token(
        user_id=str(current_admin.id),
        role="super_admin",
    )

    return {
        "message": "Microsoft Authenticator has been enabled successfully.",
        "access_token": access_token,
        "token_type": "bearer",
    }


# Super Admin: Verify Authenticator during subsequent logins


# Super Admin: Verify Authenticator during subsequent logins
@router.post(
    "/super-admin/verify-mfa",
    response_model=SuperAdminLoginResponse,
)
def verify_super_admin_mfa(
    data: SuperAdminMFAVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
    challenge_data=Depends(get_super_admin_mfa_challenge),
):
    current_admin, challenge = challenge_data

    if not current_admin.is_totp_enabled or not current_admin.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authenticator MFA is not configured.",
        )

    if challenge.attempts >= 5:
        challenge.is_used = True
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum MFA verification attempts exceeded. Please log in again.",
        )

    verified_counter = verify_totp_code(
        current_admin.totp_secret,
        data.code,
        current_admin.last_totp_counter,
    )

    if verified_counter is None:
        challenge.attempts += 1

        if challenge.attempts >= 5:
            challenge.is_used = True

        db.commit()

        log_login_activity(
            db=db,
            email=current_admin.email,
            auth_method="authenticator",
            status="failed",
            request=request,
            super_admin_id=current_admin.id,
            failure_reason="Invalid authenticator code",
            is_suspicious=challenge.attempts >= 3,
            suspicious_reason=(
                "Repeated failed MFA verification attempts"
                if challenge.attempts >= 3
                else None
            ),
        )

        if challenge.attempts >= 3:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect MFA attempts. Please log in again.",
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or already used authenticator verification code.",
        )

    current_admin.last_totp_counter = verified_counter
    challenge.is_used = True

    db.commit()

    log_login_activity(
        db=db,
        email=current_admin.email,
        auth_method="authenticator",
        status="success",
        request=request,
        super_admin_id=current_admin.id,
    )

    access_token = create_access_token(
        user_id=str(current_admin.id),
        role="super_admin",
    )

    return SuperAdminLoginResponse(
        access_token=access_token,
        token_type="bearer",
    )


# Ban accounts route
@router.post("/users/{user_id}/ban", response_model= AccountSecurityActionResponse,)
def ban_user_account(
    user_id: UUID,
    data: AccountBanRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_or_super_admin),
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found.",
        )

    if user.role not in ["customer", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account cannot be banned.",
        )

    if user.is_banned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account is already banned.",
        )

    reason = data.reason.strip()

    if len(reason) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid reason for banning this account.",
        )

    user.is_banned = True
    user.ban_reason = reason
    user.banned_at = datetime.now(timezone.utc)
    user.banned_by = current_admin.id

    action = AccountSecurityAction(
        target_user_id=user.id,
        target_email=user.email,
        target_role=user.role,
        performed_by_super_admin_id=current_admin.id,
        action_type="ban",
        reason=reason,
    )

    db.add(action)
    db.commit()
    db.refresh(action)

    return action


@router.post(
    "/users/{user_id}/reinstate",
    response_model=AccountSecurityActionResponse,
)
def reinstate_user_account(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_or_super_admin),
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found.",
        )

    if user.role not in ["customer", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account cannot be reinstated.",
        )

    if not user.is_banned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account is not currently banned.",
        )

    user.is_banned = False
    user.ban_reason = None
    user.banned_at = None
    user.banned_by = None

    action = AccountSecurityAction(
        target_user_id=user.id,
        target_email=user.email,
        target_role=user.role,
        performed_by_super_admin_id=current_admin.id,
        action_type="reinstate",
        reason="Account reinstated",
    )

    db.add(action)
    db.commit()
    db.refresh(action)

    return action

# @router.post(
#     "/super-admin/login",
#     response_model=SuperAdminLoginChallengeResponse,
# )
# def super_admin_login(
#     data: SuperAdminLoginRequest,
#     db: Session = Depends(get_db),
# ):
#     email = str(data.email).strip().lower()

#     super_admin = db.query(SuperAdmin).filter(SuperAdmin.email == email).first()

#     if (
#         not super_admin
#         or not super_admin.is_active
#         or not verify_password(data.password, super_admin.password_hash)
#     ):
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Invalid email or password.",
#         )

#     challenge_id = uuid.uuid4()
#     expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

#     challenge = SuperAdminLoginChallenge(
#         id=challenge_id,
#         super_admin_id=super_admin.id,
#         expires_at=expires_at,
#     )
#     try:
#         db.add(challenge)
#         db.commit()
#     except Exception:
#         db.rollback()
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Unable to create MFA login challenge."
#         )

#     challenge_token = create_mfa_challenge_token(
#         super_admin_id=str(super_admin.id),
#         challenge_id=str(challenge_id),
#     )

#     return SuperAdminLoginChallengeResponse(
#         message=(
#             "Authenticator setup is required."
#             if not super_admin.is_totp_enabled
#             else "Password verified. Enter your Authenticator code."
#         ),
#         challenge_token=challenge_token,
#         available_methods=["authenticator"],
#         setup_required=not super_admin.is_totp_enabled,
#     )


