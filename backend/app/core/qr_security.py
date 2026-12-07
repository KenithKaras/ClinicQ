import hmac
import hashlib
import base64
from datetime import datetime, date
from typing import Optional
import zoneinfo

def get_clinic_today_date(tz_name: str = "Asia/Kolkata") -> date:
    """Returns today's date in the clinic's local timezone."""
    try:
        tz = zoneinfo.ZoneInfo(tz_name)
    except Exception:
        tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    return datetime.now(tz).date()

def generate_daily_qr_token(
    clinic_id: str,
    qr_secret: str,
    tz_name: str = "Asia/Kolkata",
    target_date: Optional[date] = None,
) -> str:
    """
    Generates a secure, URL-safe daily HMAC-SHA256 token for a clinic.
    Keyed with qr_secret from clinic_secrets.
    Length: 43 URL-safe characters (>= 22 required).
    """
    if target_date is None:
        target_date = get_clinic_today_date(tz_name)
    
    date_str = target_date.isoformat()
    message = f"{clinic_id}:{date_str}".encode("utf-8")
    secret_bytes = qr_secret.encode("utf-8")
    
    digest = hmac.new(secret_bytes, message, hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")
    return token

def validate_daily_qr_token(
    clinic_id: str,
    qr_secret: str,
    tz_name: str,
    token_to_test: str,
) -> bool:
    """
    Validates a daily QR token using constant-time comparison against today's date in the clinic's timezone.
    Rejects missing, yesterday's, other clinics', and tampered tokens.
    """
    if not token_to_test or len(token_to_test) < 22:
        return False
    
    expected_token = generate_daily_qr_token(clinic_id, qr_secret, tz_name)
    return hmac.compare_digest(token_to_test, expected_token)
