import time
from collections import defaultdict
from threading import Lock
from typing import Dict, List
from fastapi import HTTPException, status, Request

class InMemoryRateLimiter:
    def __init__(self):
        # Key: (ip, action) -> list of timestamps
        self._requests: Dict[str, List[float]] = defaultdict(list)
        self._lock = Lock()

    def check(self, ip: str, action: str, max_requests: int, window_seconds: int) -> bool:
        """
        Sliding-window in-memory rate limiter.
        Returns True if request is allowed, False if rate-limited.
        """
        now = time.time()
        key = f"{ip}:{action}"
        
        with self._lock:
            cutoff = now - window_seconds
            # Filter out requests older than the window
            timestamps = [t for t in self._requests[key] if t > cutoff]
            
            if len(timestamps) >= max_requests:
                self._requests[key] = timestamps
                return False
            
            timestamps.append(now)
            self._requests[key] = timestamps
            return True

    def is_locked_out(self, key: str, action: str, max_failures: int, window_seconds: int) -> bool:
        now = time.time()
        map_key = f"{key}:{action}"
        with self._lock:
            cutoff = now - window_seconds
            timestamps = [t for t in self._requests[map_key] if t > cutoff]
            self._requests[map_key] = timestamps
            return len(timestamps) >= max_failures

    def record_failure(self, key: str, action: str, window_seconds: int):
        now = time.time()
        map_key = f"{key}:{action}"
        with self._lock:
            cutoff = now - window_seconds
            timestamps = [t for t in self._requests[map_key] if t > cutoff]
            timestamps.append(now)
            self._requests[map_key] = timestamps

    def reset_failures(self, key: str, action: str):
        map_key = f"{key}:{action}"
        with self._lock:
            self._requests.pop(map_key, None)

rate_limiter = InMemoryRateLimiter()

def get_client_ip(request: Request) -> str:
    """Extracts client IP, respecting X-Forwarded-For if available."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"

def enforce_rate_limit(
    request: Request, 
    action: str, 
    max_requests: int, 
    window_seconds: int = 600,
    key_override: str = None
):
    """
    Enforces rate limit. Raises HTTP 429 if threshold is exceeded.
    Supports key_override (e.g. access_token for patient status) to prevent shared clinic WiFi IP collisions.
    """
    key = key_override if key_override else get_client_ip(request)
    allowed = rate_limiter.check(key, action, max_requests, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a moment before trying again."
        )

def check_password_lockout(user_id: str, max_failures: int = 5, window_seconds: int = 900):
    """Checks if user has exceeded 5 failed password attempts in 15 minutes."""
    if rate_limiter.is_locked_out(user_id, "pwd_fail", max_failures, window_seconds):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed password attempts. Account temporarily locked for 15 minutes."
        )

def record_password_failure(user_id: str, max_failures: int = 5, window_seconds: int = 900):
    """Records a failed password attempt and raises 429 if threshold reached."""
    rate_limiter.record_failure(user_id, "pwd_fail", window_seconds)
    if rate_limiter.is_locked_out(user_id, "pwd_fail", max_failures, window_seconds):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed password attempts. Account temporarily locked for 15 minutes."
        )

def reset_password_failures(user_id: str):
    """Clears failed attempts on successful authentication."""
    rate_limiter.reset_failures(user_id, "pwd_fail")
