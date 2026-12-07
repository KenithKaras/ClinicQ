import re
from typing import Optional
from pydantic import BaseModel, Field, field_validator

class BookingCreateRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=50)
    qr_token: str = Field(..., min_length=22)
    name: str = Field(..., min_length=2, max_length=80)
    phone: str = Field(..., min_length=10, max_length=15)
    reason: Optional[str] = Field(default="", max_length=300)
    whatsapp_opt_in: bool = Field(default=False)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        trimmed = v.strip()
        if len(trimmed) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        if len(trimmed) > 80:
            raise ValueError("Full name cannot exceed 80 characters.")
        return trimmed

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: Optional[str]) -> str:
        if not v:
            return ""
        trimmed = v.strip()
        if len(trimmed) > 300:
            raise ValueError("Reason for visit cannot exceed 300 characters.")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_and_normalize_phone(cls, v: str) -> str:
        # Strip all spaces, dashes, parentheses
        cleaned = re.sub(r"[\s\-\(\)]", "", v)
        # Handle +91 or leading 0
        if cleaned.startswith("+91"):
            digits = cleaned[3:]
        elif cleaned.startswith("91") and len(cleaned) == 12:
            digits = cleaned[2:]
        elif cleaned.startswith("0") and len(cleaned) == 11:
            digits = cleaned[1:]
        else:
            digits = cleaned
        
        if not re.match(r"^[6-9]\d{9}$", digits):
            raise ValueError("Please provide a valid 10-digit Indian mobile number.")
        
        return f"+91{digits}"

class BookingResponse(BaseModel):
    message: str
    access_token: str
    status_url: str

class AppointmentStatusResponse(BaseModel):
    clinic_id: str
    patient_first_name: str
    clinic_name: str
    clinic_address: Optional[str] = None
    clinic_timezone: str = "Asia/Kolkata"
    status: str
    appointment_date: str
    friendly_status: str
    token_number: Optional[int] = None
    current_token: int = 0
    patients_ahead: int = 0
    estimated_wait_mins: int = 0
    estimated_wait_text: str = ""
    # Phase 5 Billing & Receipt Fields
    bill_amount: Optional[float] = None
    upi_id: Optional[str] = None
    upi_payee_name: Optional[str] = None
    upi_intent_url: Optional[str] = None
    upi_enabled: bool = False
    payment_claimed_method: Optional[str] = None
    payment_claimed_at: Optional[str] = None
    paid_at: Optional[str] = None
    payment_method: Optional[str] = None
    payment_reference: Optional[str] = None
    claim_cleared_notice: Optional[str] = None
