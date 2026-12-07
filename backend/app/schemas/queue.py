import re
from typing import Optional, List, Dict, Any
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field, field_validator

class StatusChangeRequest(BaseModel):
    status: str = Field(..., pattern=r"^(No-show|Cancelled)$")

class MarkDoneRequest(BaseModel):
    bill_amount: float = Field(..., ge=0.0, le=100000.0)

class UpdateBillRequest(BaseModel):
    bill_amount: float = Field(..., ge=0.0, le=100000.0)

class ClaimPaymentRequest(BaseModel):
    method: str = Field(..., pattern=r"^(upi|cash)$")

class MarkPaidRequest(BaseModel):
    method: str = Field(..., pattern=r"^(upi|cash)$")
    reference_note: Optional[str] = Field(default=None, max_length=100)

class ReversePaymentRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=300)

class UpiSettingsRequest(BaseModel):
    upi_id: str = Field(..., pattern=r"^[a-zA-Z0-9.\-_]{2,256}@[a-zA-Z]{2,64}$")
    upi_payee_name: str = Field(..., min_length=2, max_length=100)
    upi_enabled: bool
    password: str = Field(..., min_length=6)

class NotificationSettingsRequest(BaseModel):
    notify_sms_enabled: bool
    notify_whatsapp_enabled: bool
    notify_threshold_ahead: int = Field(default=2, ge=1, le=10)
    daily_notification_cap: int = Field(default=200, ge=10, le=1000)

class ClinicProfileSettingsRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    address: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=20)
    timezone: str = Field(default="Asia/Kolkata")
    avg_consultation_mins: int = Field(default=10, ge=1, le=120)
    receptionist_idle_minutes: int = Field(default=120, ge=15, le=480)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        trimmed = v.strip()
        if len(trimmed) < 2:
            raise ValueError("Clinic name must be at least 2 characters.")
        return trimmed

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
            return v
        except Exception:
            raise ValueError("Invalid IANA timezone name.")

    @field_validator("phone")
    @classmethod
    def validate_optional_phone(cls, v: Optional[str]) -> Optional[str]:
        if not v or not v.strip():
            return None
        cleaned = re.sub(r"[\s\-\(\)]", "", v.strip())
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

class PatientDetailsUpdateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    phone: str = Field(..., min_length=10, max_length=20)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        trimmed = v.strip()
        if len(trimmed) < 2:
            raise ValueError("Patient name must be at least 2 characters.")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = re.sub(r"[\s\-\(\)]", "", v.strip())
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

class OnboardingStepRequest(BaseModel):
    step: str = Field(..., pattern=r"^(qr_poster|tv_display)$")

class WalkInRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=20)
    reason: Optional[str] = Field(default="", max_length=300)
    whatsapp_opt_in: bool = Field(default=False)

    @field_validator("phone")
    @classmethod
    def validate_optional_phone(cls, v: Optional[str]) -> Optional[str]:
        if not v or not v.strip():
            return None
        cleaned = re.sub(r"[\s\-\(\)]", "", v.strip())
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

class AppointmentSummaryItem(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    patient_phone: Optional[str] = None
    masked_phone: Optional[str] = None
    status: str
    reason: Optional[str] = None
    bill_amount: float = 0.0
    access_token: str
    token_id: Optional[str] = None
    token_number: Optional[int] = None
    requeue_order: Optional[int] = None
    whatsapp_opt_in: bool = False
    manual_resends_count: int = 0
    has_failed_notification: bool = False
    created_at: str

class TodayQueueResponse(BaseModel):
    clinic_id: str
    clinic_name: str
    date: str
    current_token: int
    total_tokens_issued: int
    pending: List[AppointmentSummaryItem]
    waiting: List[AppointmentSummaryItem]
    in_consultation: Optional[AppointmentSummaryItem] = None
    done: List[AppointmentSummaryItem]
    no_show: List[AppointmentSummaryItem]
    stats: Dict[str, Any]

class LiveQueueResponse(BaseModel):
    clinic_id: str
    clinic_name: str
    clinic_slug: str
    clinic_address: Optional[str] = None
    clinic_timezone: str = "Asia/Kolkata"
    queue_date: str
    current_token: int
    total_tokens_issued: int
    waiting_count: int
    upcoming_tokens: List[int]

class AwaitingPaymentItem(BaseModel):
    id: str
    token_number: Optional[int]
    patient_name: str
    patient_first_name: str
    patient_phone: Optional[str] = None
    masked_phone: Optional[str] = None
    bill_amount: float
    appointment_date: str
    done_at: Optional[str] = None
    payment_claimed_method: Optional[str] = None
    payment_claimed_at: Optional[str] = None
    is_older_day: bool = False
    unpaid_since_text: Optional[str] = None

class RevenueSummary(BaseModel):
    total_revenue: float
    cash_revenue: float
    upi_revenue: float
    paid_count: int

class FinancialReportResponse(BaseModel):
    clinic_id: str
    clinic_name: str
    timezone: str
    today: RevenueSummary
    this_week: RevenueSummary
    this_month: RevenueSummary
    unpaid_bills: List[AwaitingPaymentItem]
