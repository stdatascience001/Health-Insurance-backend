from datetime import datetime, timedelta, timezone
from threading import Lock
from hashlib import sha256

# Temporary in-memory storage
login_attempts = {}
attempts_lock = Lock()

MAX_ATTEMPTS = 5
LOCKOUT_INCREMENT_MINUTES = 15


def get_attempt_key(email: str, request):
    ip_address = request.client.host if request.client else "unknown"

    identifier = f"{email.strip().lower()}:{ip_address}"
    hashed_identifier = sha256(identifier.encode()).hexdigest()

    return f"login_attempts:{hashed_identifier}"

def get_lockout_keys(email: str, request):
    attempt_key = get_attempt_key(email, request)

    identifier = attempt_key.replace("login_attempts:", "")

    return (
        attempt_key,
        f"login_lockout_level:{identifier}",
        f"login_lockout:{identifier}",
    )


def check_login_lockout(email: str, request):
    key = get_attempt_key(email, request)
    now = datetime.now(timezone.utc)

    with attempts_lock:
        record = login_attempts.get(key)

        if not record:
            return 0

        locked_until = record.get("locked_until")

        if locked_until and now < locked_until:
            return max(1, int((locked_until - now).total_seconds()))

        # Lockout expired: allow another set of five attempts.
        if locked_until and now >= locked_until:
            record["locked_until"] = None
            record["failed_attempts"] = 0

        return 0


def record_failed_login(email: str, request):
    key = get_attempt_key(email, request)

    with attempts_lock:
        record = login_attempts.setdefault(
            key,
            {
                "failed_attempts": 0,
                "lockout_level": 0,
                "locked_until": None,
            },
        )

        record["failed_attempts"] += 1

        if record["failed_attempts"] >= MAX_ATTEMPTS:
            record["lockout_level"] += 1
            lockout_minutes = (
                LOCKOUT_INCREMENT_MINUTES * record["lockout_level"]
            )

            record["locked_until"] = (
                datetime.now(timezone.utc)
                + timedelta(minutes=lockout_minutes)
            )

            record["failed_attempts"] = 0

            return lockout_minutes

        return 0


def reset_login_attempts(email: str, request):
    key = get_attempt_key(email, request)

    with attempts_lock:
        login_attempts.pop(key, None)
