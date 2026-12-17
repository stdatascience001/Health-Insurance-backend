from hashlib import sha256

from app.core.redis import redis_client

MAX_ATTEMPTS = 5
LOCKOUT_INCREMENT_MINUTES = 15
FAILED_ATTEMPT_WINDOW_MINUTES = 15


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
    _, _, lockout_key = get_lockout_keys(email, request)

    remaining_seconds = redis_client.ttl(lockout_key)

    if remaining_seconds > 0:
        return remaining_seconds

    return 0


RECORD_FAILED_LOGIN_SCRIPT = """
local lockout_key = KEYS[3]

-- Check whether an existing lockout is active.
local remaining = redis.call('TTL', lockout_key)

if remaining > 0 then
    return math.ceil(remaining / 60)
end

-- Increment failed attempts.
local attempts = redis.call('INCR', KEYS[1])
-- Set expiry when the first attempt occurs
if attempts == 1 then redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3])) end
if attempts >= tonumber(ARGV[1]) then

    -- Increase lockout level.
    local level = redis.call('INCR', KEYS[2])

    -- Calculate escalating lockout duration.
    local lockout_minutes = tonumber(ARGV[2]) * level
    local lockout_seconds = lockout_minutes * 60

    -- Store lockout with automatic expiry.
    redis.call('SET', lockout_key, '1', 'EX', lockout_seconds)

    -- Reset failed attempts.
    redis.call('DEL', KEYS[1])

    return lockout_minutes
end

return 0
"""


def record_failed_login(email: str, request):
    attempts_key, level_key, lockout_key = get_lockout_keys(email, request)

    result = redis_client.eval(
        RECORD_FAILED_LOGIN_SCRIPT,
        3,
        attempts_key,
        level_key,
        lockout_key,
        MAX_ATTEMPTS,
        LOCKOUT_INCREMENT_MINUTES,
        FAILED_ATTEMPT_WINDOW_MINUTES * 60,
    )

    return int(result)


def reset_login_attempts(email: str, request):
    attempts_key, level_key, lockout_key = get_lockout_keys(email, request)

    redis_client.delete(
        attempts_key,
        level_key,
        lockout_key,
    )
