import os
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    ENVIRONMENT: str = "production" # Default fail-safe: production. Local dev must set ENVIRONMENT=development explicitly
    DEBUG: bool = False

    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SERVICE_ROLE_KEY: str

    SECRET_KEY: str = "default-insecure-secret-key-32-bytes-long!!"
    ENCRYPTION_KEY: str = "default-insecure-32-char-key-1234"

    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:5173"

    # Rate limiting & Proxy configuration
    TRUSTED_PROXY_IPS: str = "127.0.0.1,::1"
    TRUSTED_PROXY_HOPS: int = 1
    MAX_REQUEST_BODY_BYTES: int = 1_048_576 # 1 MB

    # Cloudflare Turnstile (Optional - for clinic signup bot prevention)
    CF_TURNSTILE_SECRET_KEY: Optional[str] = None

    # Error tracking
    SENTRY_DSN: Optional[str] = None

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def trusted_proxy_ips_list(self) -> List[str]:
        return [ip.strip() for ip in self.TRUSTED_PROXY_IPS.split(",") if ip.strip()]

settings = Settings()
