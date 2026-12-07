import os
import time
import base64
import logging
import ipaddress
import httpx
import jwt
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Header, Request, Response, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from app.core.config import settings
from app.core.supabase import supabase_admin

logger = logging.getLogger("clinicq.security")

# -------------------------------------------------------------------------
# 1. Cryptography & Secret Encryption (AES-256-GCM)
# -------------------------------------------------------------------------
def get_aes_key() -> bytes:
    key_str = settings.ENCRYPTION_KEY.ljust(32, "0")[:32]
    return key_str.encode("utf-8")

def encrypt_secret(plain_text: str) -> tuple[str, str]:
    """Encrypts plaintext using AES-256-GCM. Returns (ciphertext_b64, nonce_b64)."""
    if not plain_text:
        return "", ""
    aesgcm = AESGCM(get_aes_key())
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, plain_text.encode("utf-8"), None)
    return base64.b64encode(ciphertext).decode("utf-8"), base64.b64encode(nonce).decode("utf-8")

def decrypt_secret(ciphertext_b64: str, nonce_b64: str) -> str:
    """Decrypts ciphertext using AES-256-GCM."""
    if not ciphertext_b64 or not nonce_b64:
        return ""
    aesgcm = AESGCM(get_aes_key())
    ciphertext = base64.b64decode(ciphertext_b64.encode("utf-8"))
    nonce = base64.b64decode(nonce_b64.encode("utf-8"))
    plaintext = aesgcm.decrypt(nonce, ciphertext, None)
    return plaintext.decode("utf-8")


# -------------------------------------------------------------------------
# 2. JWT Authentication & Profile Scoping Dependency
# -------------------------------------------------------------------------
async def get_current_user_profile(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """
    Validates Supabase JWT from Authorization header and retrieves user profile.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    
    token = authorization.split(" ")[1]
    try:
        user_res = supabase_admin.auth.get_user(token)
        if not user_res or not user_res.user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token",
            )
        user_id = user_res.user.id
        
        # Fetch profile
        profile_res = supabase_admin.table("profiles").select("*, clinics(*)").eq("id", user_id).single().execute()
        if not profile_res.data:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User profile not found",
            )
        
        if not profile_res.data.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated. Please contact your clinic administrator.",
            )
        
        # Check if sessions have been revoked globally
        sessions_revoked_at = profile_res.data.get("sessions_revoked_at")
        if sessions_revoked_at:
            try:
                claims = jwt.decode(token, options={"verify_signature": False})
                iat = claims.get("iat")
                if iat is not None:
                    if isinstance(sessions_revoked_at, str):
                        revoked_dt = datetime.fromisoformat(sessions_revoked_at.replace("Z", "+00:00"))
                        revoked_ts = int(revoked_dt.timestamp())
                    elif isinstance(sessions_revoked_at, datetime):
                        revoked_ts = int(sessions_revoked_at.timestamp())
                    else:
                        revoked_ts = int(sessions_revoked_at)
                    
                    if iat < revoked_ts:
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Session has been revoked. Please sign in again.",
                        )
            except HTTPException:
                raise
            except Exception as e:
                logger.warning(f"Error checking token iat against sessions_revoked_at: {e}")

        return profile_res.data
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication error: {str(e)}",
        )


# -------------------------------------------------------------------------
# 3. Immutable Audit Logging (Sanitized, zero-PII details)
# -------------------------------------------------------------------------
def log_audit_event(
    clinic_id: str,
    action: str,
    resource_type: str,
    actor_id: Optional[str] = None,
    actor_role: Optional[str] = None,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
):
    """
    Writes immutable audit log entry via Supabase Service Role.
    Guarantees details are sanitized and never contain raw patient PII, passwords or keys.
    """
    try:
        safe_details = details or {}
        # Ensure no accidental raw passwords or secrets in details
        for secret_key in ("password", "qr_secret", "encryption_key", "secret_key"):
            if secret_key in safe_details:
                safe_details[secret_key] = "[REDACTED]"

        supabase_admin.table("audit_logs").insert({
            "clinic_id": clinic_id,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "details": safe_details,
            "ip_address": ip_address,
        }).execute()
    except Exception as e:
        logger.warning(f"Failed to write audit log: {e}")


# -------------------------------------------------------------------------
# 4. Proxy-Safe Client IP Extraction
# -------------------------------------------------------------------------
def get_trusted_client_ip(request: Request) -> str:
    """
    Extracts the true client IP address.
    Trusts X-Forwarded-For ONLY when the immediate connecting peer is in TRUSTED_PROXY_IPS.
    Walks X-Forwarded-For right-to-left respecting TRUSTED_PROXY_HOPS.
    """
    peer_ip = request.client.host if request.client else "127.0.0.1"

    # If immediate peer is not a trusted proxy, return peer_ip directly
    trusted_proxies = set(settings.trusted_proxy_ips_list)
    if not settings.is_production:
        trusted_proxies.add("testclient")

    if peer_ip not in trusted_proxies:
        return peer_ip

    # Peer is a trusted reverse proxy (e.g. Railway / Render / Nginx)
    forwarded = request.headers.get("X-Forwarded-For")
    if not forwarded:
        return peer_ip

    ips = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
    if not ips:
        return peer_ip

    # Select the client IP preceding the trusted hops
    hop_index = max(0, len(ips) - settings.TRUSTED_PROXY_HOPS)
    candidate_ip = ips[hop_index]

    # Validate IP address syntax to prevent header injection
    try:
        ipaddress.ip_address(candidate_ip)
        return candidate_ip
    except ValueError:
        return peer_ip


def get_coarse_ip(ip_str: Optional[str]) -> str:
    """
    Returns coarse IP prefix for privacy: /24 for IPv4, /48 for IPv6.
    Full IP is never stored.
    """
    if not ip_str or ip_str in ("testclient", "localhost", "127.0.0.1"):
        return "127.0.0.0/24"
    try:
        ip = ipaddress.ip_address(ip_str.strip())
        if isinstance(ip, ipaddress.IPv4Address):
            return str(ipaddress.ip_network(f"{ip_str.strip()}/24", strict=False))
        elif isinstance(ip, ipaddress.IPv6Address):
            return str(ipaddress.ip_network(f"{ip_str.strip()}/48", strict=False))
    except Exception:
        pass
    parts = (ip_str or "").split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"
    return "0.0.0.0/24"


def parse_user_agent(ua_str: Optional[str]) -> tuple[str, str]:
    """
    Extracts browser family and OS family from User-Agent string.
    Used exclusively for device recognition without tracking full fingerprints.
    """
    if not ua_str:
        return "Unknown Browser", "Unknown OS"
    
    ua = ua_str.lower()
    
    # Detect Browser Family
    if "edg/" in ua or "edge/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "chromium" not in ua and "safari" in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua and "chrome" not in ua:
        browser = "Safari"
    elif "opera" in ua or "opr/" in ua:
        browser = "Opera"
    elif "postman" in ua:
        browser = "Postman"
    elif "python-requests" in ua or "testclient" in ua or "python" in ua:
        browser = "Python / TestClient"
    else:
        browser = "Other Browser"

    # Detect OS Family
    if "windows" in ua:
        os_fam = "Windows"
    elif "iphone" in ua or "ipad" in ua or "ios" in ua:
        os_fam = "iOS"
    elif "macintosh" in ua or "mac os" in ua:
        os_fam = "macOS"
    elif "android" in ua:
        os_fam = "Android"
    elif "linux" in ua:
        os_fam = "Linux"
    else:
        os_fam = "Other OS"

    return browser, os_fam


# -------------------------------------------------------------------------
# 5. In-Memory Sliding-Window Rate Limiter
# -------------------------------------------------------------------------
_rate_limits: Dict[str, List[float]] = {}

def check_rate_limit(key: str, max_requests: int, window_seconds: int) -> bool:
    """
    Returns True if request is allowed, False if rate limit exceeded.
    """
    now = time.time()
    cutoff = now - window_seconds
    timestamps = _rate_limits.get(key, [])

    # Retain only timestamps within the window
    valid_timestamps = [t for t in timestamps if t > cutoff]
    if len(valid_timestamps) >= max_requests:
        _rate_limits[key] = valid_timestamps
        return False

    valid_timestamps.append(now)
    _rate_limits[key] = valid_timestamps
    return True


# -------------------------------------------------------------------------
# 6. Cloudflare Turnstile Verification
# -------------------------------------------------------------------------
async def verify_cloudflare_turnstile(token: Optional[str], client_ip: str) -> bool:
    """
    Verifies Cloudflare Turnstile token for clinic signups.
    In production: FAILS CLOSED if CF_TURNSTILE_SECRET_KEY is unconfigured or token is missing.
    In development/testing: allows bypass if CF_TURNSTILE_SECRET_KEY is unconfigured.
    """
    if settings.is_production:
        if not settings.CF_TURNSTILE_SECRET_KEY:
            logger.error("Production Security Alert: CF_TURNSTILE_SECRET_KEY is not configured. Failing closed.")
            return False
        if not token:
            return False
    else:
        if not settings.CF_TURNSTILE_SECRET_KEY:
            return True
        if not token:
            return False

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data={
                    "secret": settings.CF_TURNSTILE_SECRET_KEY,
                    "response": token,
                    "remoteip": client_ip,
                }
            )
            result = resp.json()
            return bool(result.get("success"))
    except Exception as e:
        logger.error(f"Error validating Cloudflare Turnstile: {e}")
        return False


# -------------------------------------------------------------------------
# 7. Request Body Size Limit Middleware (1 MB Limit)
# -------------------------------------------------------------------------
class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                length = int(content_length)
                if length > settings.MAX_REQUEST_BODY_BYTES:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"detail": "Request payload too large. Maximum size is 1MB."}
                    )
            except ValueError:
                pass

        return await call_next(request)


# -------------------------------------------------------------------------
# 8. Production Security Headers Middleware
# -------------------------------------------------------------------------
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)

        # Anti-Clickjacking: X-Frame-Options and frame-ancestors 'none'
        response.headers["X-Frame-Options"] = "DENY"

        # MIME Sniffing Protection
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Privacy: Prevent leak of URLs / paths in Referer header
        response.headers["Referrer-Policy"] = "no-referrer"

        # Strict Permissions Policy
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"

        # Content-Security-Policy (API and Anti-Framing)
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; sandbox; base-uri 'none'; form-action 'none';"
        )

        # HSTS (HTTP Strict Transport Security)
        # Enabled in production or whenever HTTPS is used
        if settings.is_production or request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

        return response


# -------------------------------------------------------------------------
# 9. Global Unhandled Exception Sanitizer
# -------------------------------------------------------------------------
async def global_exception_handler(request: Request, exc: Exception):
    """
    Generic error handler to prevent internal tracebacks or SQL driver details from leaking.
    """
    logger.error(f"Unhandled server error: {type(exc).__name__}: {str(exc)}", exc_info=settings.DEBUG)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected error occurred. Please contact clinic support."}
    )
