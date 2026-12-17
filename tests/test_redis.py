from starlette.requests import Request
from app.core.redis import redis_client
from app.service.rate_limit_service import (
    record_failed_login,
    reset_login_attempts,
    get_lockout_keys,
)

request = Request({
    "type": "http",
    "method": "POST",
    "path": "/login",
    "headers": [],
    "client": ("127.0.0.1", 12345),
    "server": ("127.0.0.1", 8000),
    "scheme": "http",
})

email = "redis-escalation-test@example.com"

reset_login_attempts(email, request)

attempts_key, level_key, lockout_key = get_lockout_keys(email, request)

for cycle in range(1, 4):
    lockout_minutes = 0

    for _ in range(5):
        lockout_minutes = record_failed_login(email, request)
    # Simulate expiry of the active lockout.
    redis_client.delete(lockout_key)

reset_login_attempts(email, request)