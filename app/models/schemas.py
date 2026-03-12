from pydantic import BaseModel, EmailStr
from datetime import date, datetime
from typing import Optional
from app.models.models import RoomStatus, BookingStatus, PaymentStatus, PaymentType, ListingPlatform


class AddOnSelection(BaseModel):
    addon_key: str
    quantity: int = 1  # for per-trip items like airport transport


class InquiryForm(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    phone: Optional[str] = None
    room_id: Optional[int] = None
    check_in: date
    check_out: date
    num_guests: int = 1
    message: Optional[str] = None
    employment: Optional[str] = None
    reason_for_stay: Optional[str] = None
    selected_addons: list[AddOnSelection] = []


class PricingBreakdown(BaseModel):
    weekly_base_rent: float
    weekly_cleaning_fee: float
    weekly_utility_fee: float
    weekly_common_area_fee: float
    weekly_insurance_fee: float
    weekly_subtotal: float  # base + fees
    weekly_addons: float
    weekly_total: float  # subtotal + addons
    total_weeks: float
    total_amount: float
    security_deposit: float  # 2 months = $6,800
    addons: list[dict] = []


class BookingResponse(BaseModel):
    id: int
    room_name: str
    check_in: date
    check_out: date
    pricing: PricingBreakdown
    status: BookingStatus

    class Config:
        from_attributes = True


class RoomResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    house: str
    floor: Optional[str]
    room_type: Optional[str]
    beds: Optional[str]
    has_private_bath: bool
    has_ocean_view: bool
    amenities: list
    weekly_base_rent: float
    estimated_weekly_total: float  # base + fees
    monthly_total: float
    status: RoomStatus
    photos: list
    max_occupants: int

    class Config:
        from_attributes = True


class TenantResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str
    phone: Optional[str]
    source_platform: ListingPlatform
    created_at: datetime

    class Config:
        from_attributes = True


class PaymentCreate(BaseModel):
    booking_id: int
    amount: float
    payment_type: PaymentType = PaymentType.RENT
    payment_method: Optional[str] = None
    transaction_ref: Optional[str] = None


class DashboardStats(BaseModel):
    total_rooms: int
    occupied_rooms: int
    available_rooms: int
    active_bookings: int
    pending_inquiries: int
    monthly_revenue: float
    occupancy_rate: float
    upcoming_checkouts: list


class ChatMessage(BaseModel):
    message: str
    tenant_id: Optional[int] = None


class MaintenanceRequestCreate(BaseModel):
    room_id: int
    title: str
    description: Optional[str] = None
    priority: str = "normal"
