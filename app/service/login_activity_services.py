from app.models.login_activity import LoginActivity

def log_login_activity(
    db,
    email: str,
    auth_method: str,
    status: str,
    request,
    user_id=None,
    super_admin_id=None,
    failure_reason=None,
    is_suspicious=False,
    suspicious_reason=None,
):
    activity = LoginActivity(
        user_id=user_id,
        super_admin_id=super_admin_id,
        email=email,
        auth_method=auth_method,
        status=status,
        failure_reason=failure_reason,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        is_suspicious=is_suspicious,
        suspicious_reason=suspicious_reason,
    )

    db.add(activity)
    db.commit()

    return activity
