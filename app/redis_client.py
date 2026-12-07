from functools import lru_cache

from redis import Redis

from app.config import settings

# @lru_cache(maxsize=1) caches the single Redis client returned on the first call.
# Every future call to get_redis_conn() returns that exact same Redis object from memory.
# instead of creating a brand-new TCP connection pool on every HTTP request.
# Because this is inside a function, it STILL stays lazy(nothing runs at import time)

@lru_cache(maxsize=1)
def get_redis_conn() -> Redis:
    """Return a single shared Redis client configured from app settings."""
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port
    )