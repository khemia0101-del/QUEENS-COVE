import enum
from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, String, Float, Text, DateTime, Date, Boolean,
    Enum, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from app.models.database import Base


class RoomStatus(str, enum.Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    MAINTENANCE = "maintenance"
    RESERVED = "reserved"


class BookingStatus(str, enum.Enum):
    INQUIRY = "inquiry"
    APPLICATION = "application"
    APPROVED = "approved"
    CONFIRMED = "confirmed"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    OVERDUE = "overdue"
    PARTIAL = "partial"
    REFUNDED = "refunded"


class PaymentType(str, enum.Enum):
    RENT = "rent"
    DEPOSIT_FIRST_HALF = "deposit_first_half"
    DEPOSIT_SECOND_HALF = "deposit_second_half"
    DEPOSIT_REFUND = "deposit_refund"
    ADDON = "addon"
    FEE = "fee"
    REFUND = "refund"


class ListingPlatform(str, enum.Enum):
    WEBSITE = "website"
    FURNISHED_FINDER = "furnished_finder"
    AIRBNB = "airbnb"
    VRBO = "vrbo"
    CRAIGSLIST = "craigslist"
    FACEBOOK = "facebook"
    BOOKING_COM = "booking_com"


class MessageDirection(str, enum.Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class Room(Base):
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    house = Column(String(50), nullable=False)  # "front_house" or "back_house"
    floor = Column(String(20))  # "downstairs" or "upstairs"
    room_type = Column(String(50))  # "master", "standard", "studio"
    beds = Column(String(100))  # e.g. "1 Queen" or "2 Twin"
    has_private_bath = Column(Boolean, default=False)
    has_ocean_view = Column(Boolean, default=False)
    has_kitchen_access = Column(Boolean, default=True)
    amenities = Column(JSON, default=list)  # ["wifi", "ac", "parking", ...]
    weekly_base_rent = Column(Float, default=600.0)
    monthly_base_rent = Column(Float, default=2100.0)
    status = Column(Enum(RoomStatus), default=RoomStatus.AVAILABLE)
    photos = Column(JSON, default=list)  # list of photo URLs
    max_occupants = Column(Integer, default=2)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    bookings = relationship("Booking", back_populates="room")
    listings = relationship("PlatformListing", back_populates="room")


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False)
    phone = Column(String(20))
    id_verified = Column(Boolean, default=False)
    background_check = Column(String(50))  # "pending", "passed", "failed"
    employment = Column(String(255))
    reason_for_stay = Column(Text)
    emergency_contact_name = Column(String(200))
    emergency_contact_phone = Column(String(20))
    notes = Column(Text)
    source_platform = Column(Enum(ListingPlatform), default=ListingPlatform.WEBSITE)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    bookings = relationship("Booking", back_populates="tenant")
    messages = relationship("Message", back_populates="tenant")


class Booking(Base):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    check_in = Column(Date, nullable=False)
    check_out = Column(Date, nullable=False)

    # Pricing breakdown
    weekly_base_rent = Column(Float, nullable=False)
    weekly_cleaning_fee = Column(Float, default=100.0)
    weekly_utility_fee = Column(Float, default=125.0)
    weekly_common_area_fee = Column(Float, default=50.0)
    weekly_insurance_fee = Column(Float, default=50.0)
    weekly_total = Column(Float, nullable=False)  # base + all fees
    total_amount = Column(Float, nullable=False)   # weekly_total * weeks

    # Deposit — 2 months
    security_deposit = Column(Float, default=6800.0)
    deposit_first_half_paid = Column(Boolean, default=False)
    deposit_second_half_paid = Column(Boolean, default=False)

    status = Column(Enum(BookingStatus), default=BookingStatus.INQUIRY)
    source_platform = Column(Enum(ListingPlatform), default=ListingPlatform.WEBSITE)
    special_requests = Column(Text)
    house_rules_accepted = Column(Boolean, default=False)
    lease_signed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    room = relationship("Room", back_populates="bookings")
    tenant = relationship("Tenant", back_populates="bookings")
    payments = relationship("Payment", back_populates="booking")
    addons = relationship("BookingAddOn", back_populates="booking")


class BookingAddOn(Base):
    __tablename__ = "booking_addons"

    id = Column(Integer, primary_key=True, autoincrement=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False)
    addon_key = Column(String(50), nullable=False)  # matches keys in settings.ADDON_PRICES
    label = Column(String(200), nullable=False)
    weekly_price = Column(Float)
    per_trip_price = Column(Float)
    quantity = Column(Integer, default=1)  # for per-trip items
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    booking = relationship("Booking", back_populates="addons")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False)
    amount = Column(Float, nullable=False)
    payment_type = Column(Enum(PaymentType), default=PaymentType.RENT)
    status = Column(Enum(PaymentStatus), default=PaymentStatus.PENDING)
    due_date = Column(Date, nullable=False)
    paid_date = Column(Date)
    payment_method = Column(String(50))  # "zelle", "venmo", "cash", "check"
    transaction_ref = Column(String(255))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    booking = relationship("Booking", back_populates="payments")


class PlatformListing(Base):
    __tablename__ = "platform_listings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False)
    platform = Column(Enum(ListingPlatform), nullable=False)
    external_listing_id = Column(String(255))
    listing_url = Column(String(500))
    is_active = Column(Boolean, default=True)
    last_synced = Column(DateTime)
    listing_data = Column(JSON)  # platform-specific data
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    room = relationship("Room", back_populates="listings")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"))
    direction = Column(Enum(MessageDirection), nullable=False)
    channel = Column(String(50))  # "email", "sms", "platform", "website"
    platform = Column(Enum(ListingPlatform))
    subject = Column(String(500))
    body = Column(Text, nullable=False)
    ai_generated = Column(Boolean, default=False)
    ai_approved = Column(Boolean, default=False)  # owner approved AI draft
    sent_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="messages")


class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(Integer, ForeignKey("rooms.id"))
    tenant_id = Column(Integer, ForeignKey("tenants.id"))
    title = Column(String(255), nullable=False)
    description = Column(Text)
    priority = Column(String(20), default="normal")  # "low", "normal", "high", "urgent"
    status = Column(String(20), default="open")  # "open", "in_progress", "completed"
    resolved_at = Column(DateTime)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    action = Column(String(100), nullable=False)
    details = Column(JSON)
    result = Column(Text)
    requires_approval = Column(Boolean, default=False)
    approved = Column(Boolean)
    created_at = Column(DateTime, default=datetime.utcnow)
