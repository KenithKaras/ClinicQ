from typing import Optional
from pydantic import BaseModel, EmailStr, Field

class ClinicRegisterRequest(BaseModel):
    clinic_name: str = Field(..., min_length=2, max_length=100)
    slug: str = Field(..., min_length=2, max_length=50, pattern=r"^[a-z0-9-]+$")
    doctor_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=10, description="Owner password must be at least 10 characters.")
    phone: Optional[str] = None
    address: Optional[str] = None
    timezone: str = Field(default="Asia/Kolkata")
    turnstile_token: Optional[str] = None

class StaffCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=10, description="Staff password must be at least 10 characters.")
    phone: Optional[str] = None
    role: str = Field(default="receptionist", pattern=r"^(receptionist)$")

class ClinicResponse(BaseModel):
    id: str
    name: str
    slug: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    timezone: str

class ProfileResponse(BaseModel):
    id: str
    clinic_id: str
    role: str
    full_name: str
    phone: Optional[str] = None
    is_active: bool

class RegisterResponse(BaseModel):
    message: str
    clinic: ClinicResponse
    user: ProfileResponse

class StaffListItem(BaseModel):
    id: str
    full_name: str
    email: Optional[str] = None
    role: str
    phone: Optional[str] = None
    is_active: bool
    created_at: str

class StaffListResponse(BaseModel):
    count: int
    staff: list[StaffListItem]

class StaffStatusUpdateRequest(BaseModel):
    is_active: bool

class StaffPasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=10, description="New password must be at least 10 characters.")
    owner_password: str = Field(..., min_length=1, description="Owner password required for re-verification.")

class SessionStartedRequest(BaseModel):
    device_name: Optional[str] = None
