
import redis
from redis.exceptions import RedisError

from app.core.config import settings


redis_client = redis.Redis.from_url(
    settings.REDIS_URL,
    protocol=2,
    decode_responses=True,
)


def get_redis():
    return redis_client


def check_redis_connection():
    try:
        return redis_client.ping()
    except RedisError:
        return False
