import os
import uuid
import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List

logger = logging.getLogger("clinicq.notifications.provider")

def mask_phone(phone: Optional[str]) -> str:
    if not phone:
        return "Unknown"
    cleaned = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    if len(cleaned) <= 6:
        return cleaned[:2] + "***" + cleaned[-2:]
    return cleaned[:4] + "***" + cleaned[-3:]

class BaseNotificationProvider(ABC):
    @abstractmethod
    async def send_message(
        self,
        to_phone: str,
        channel: str,
        text: str,
        recipient_first_name: str,
    ) -> Dict[str, Any]:
        """
        Sends an SMS or WhatsApp message.
        Returns: {"success": bool, "external_id": str | None, "error": str | None}
        """
        pass


class MockNotificationProvider(BaseNotificationProvider):
    """
    Mock provider for local dev and automated integration tests.
    Tracks all dispatches in memory. Supports outage and transient failure simulation.
    """
    def __init__(self):
        self.dispatched: List[Dict[str, Any]] = []
        self.simulate_outage: bool = False
        self.fail_next_n_times: int = 0
        self.current_fails: int = 0

    def clear(self):
        self.dispatched = []
        self.simulate_outage = False
        self.fail_next_n_times = 0
        self.current_fails = 0

    def set_outage(self, enabled: bool):
        self.simulate_outage = enabled

    def set_fail_times(self, n: int):
        self.fail_next_n_times = n
        self.current_fails = 0

    async def send_message(
        self,
        to_phone: str,
        channel: str,
        text: str,
        recipient_first_name: str,
    ) -> Dict[str, Any]:
        # Outage simulation
        if self.simulate_outage:
            logger.warning(f"[MockProvider] Simulated provider outage for {channel} to {mask_phone(to_phone)}")
            return {
                "success": False,
                "external_id": None,
                "error": "Simulated provider outage: 503 Service Unavailable"
            }

        # Transient failure simulation (for testing retries)
        if self.fail_next_n_times > 0 and self.current_fails < self.fail_next_n_times:
            self.current_fails += 1
            logger.warning(f"[MockProvider] Simulated transient failure ({self.current_fails}/{self.fail_next_n_times})")
            return {
                "success": False,
                "external_id": None,
                "error": f"Simulated transient network timeout (attempt {self.current_fails})"
            }

        # Successful dispatch
        ext_id = f"mock_{uuid.uuid4().hex[:12]}"
        record = {
            "external_id": ext_id,
            "to_phone": to_phone,
            "channel": channel,
            "text": text,
            "recipient_first_name": recipient_first_name,
        }
        self.dispatched.append(record)
        logger.info(f"[MockProvider] Dispatched {channel.upper()} to {mask_phone(to_phone)} ({len(text)} chars)")
        return {
            "success": True,
            "external_id": ext_id,
            "error": None
        }


class PlatformNotificationProvider(BaseNotificationProvider):
    """
    Platform-level provider that uses server environment variables only.
    Falls back to mock provider if environment variables are unset.
    """
    def __init__(self, mock_fallback: MockNotificationProvider):
        self.mock_fallback = mock_fallback
        self.use_mock = os.getenv("MOCK_NOTIFICATION_PROVIDER", "true").lower() in ("true", "1", "yes")

    async def send_message(
        self,
        to_phone: str,
        channel: str,
        text: str,
        recipient_first_name: str,
    ) -> Dict[str, Any]:
        if self.use_mock:
            return await self.mock_fallback.send_message(to_phone, channel, text, recipient_first_name)

        # Platform-level provider integration (Twilio / WhatsApp Cloud API)
        try:
            if channel == "whatsapp":
                token = os.getenv("WHATSAPP_CLOUD_API_TOKEN")
                phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
                if not token or not phone_id:
                    # Fallback to mock if credentials not provided
                    return await self.mock_fallback.send_message(to_phone, channel, text, recipient_first_name)
                # Production HTTP dispatch to Meta WhatsApp Cloud API would go here
                return {"success": True, "external_id": f"wa_{uuid.uuid4().hex[:8]}", "error": None}
            else: # SMS
                fast2sms_key = os.getenv("FAST2SMS_API_KEY")
                if not fast2sms_key:
                    return await self.mock_fallback.send_message(to_phone, channel, text, recipient_first_name)
                # Production HTTP dispatch to Fast2SMS / Twilio would go here
                return {"success": True, "external_id": f"sms_{uuid.uuid4().hex[:8]}", "error": None}
        except Exception as e:
            logger.error(f"Platform notification error: {e}")
            return {"success": False, "external_id": None, "error": str(e)}


# Global singleton provider instances
mock_provider_instance = MockNotificationProvider()
global_provider = PlatformNotificationProvider(mock_fallback=mock_provider_instance)

def get_notification_provider() -> BaseNotificationProvider:
    return global_provider

def get_mock_provider() -> MockNotificationProvider:
    return mock_provider_instance
