"""
All API routes for the property management system.
Public routes: room listings, inquiry submission
Admin routes: dashboard, bookings, tenants, payments, listings, agent chat
"""

import os
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.models import (
    Room, Tenant, Booking, BookingAddOn, Payment, Message,
    MaintenanceRequest, AgentLog, PlatformListing,
    RoomStatus, BookingStatus, PaymentStatus, PaymentType,
    ListingPlatform, MessageDirection,
)
from app.models.schemas import (
    InquiryForm, RoomResponse, BookingResponse, PricingBreakdown,
    TenantResponse, PaymentCreate, ChatMessage, MaintenanceRequestCreate,
    DashboardStats,
)
from app.services.agent import agent, calculate_pricing
from app.services.platforms import platform_service
from app.services.email_service import send_inquiry_response, send_booking_confirmation
from config.settings import settings

public_router = APIRouter(prefix="/api", tags=["public"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


# ──────────────────────────────────────
# PUBLIC ROUTES
# ──────────────────────────────────────

@public_router.get("/gallery")
async def list_gallery_images():
    """List all property photos from static/images/."""
    images_dir = os.path.join(os.path.dirname(__file__), "..", "..", "static", "images")
    images_dir = os.path.abspath(images_dir)
    if not os.path.isdir(images_dir):
        return []
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    files = sorted(
        f for f in os.listdir(images_dir)
        if os.path.splitext(f)[1].lower() in exts
    )
    return [f"/static/images/{f}" for f in files]


@public_router.get("/rooms")
async def list_rooms(db: AsyncSession = Depends(get_db)):
    """List all available rooms with pricing."""
    rooms = (await db.execute(
        select(Room).where(Room.status == RoomStatus.AVAILABLE).order_by(Room.id)
    )).scalars().all()

    return [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "house": r.house,
            "floor": r.floor,
            "room_type": r.room_type,
            "beds": r.beds,
            "has_private_bath": r.has_private_bath,
            "has_ocean_view": r.has_ocean_view,
            "amenities": r.amenities or [],
            "weekly_base_rent": r.weekly_base_rent,
            "photos": r.photos or [],
            "max_occupants": r.max_occupants,
        }
        for r in rooms
    ]


@public_router.get("/rooms/{room_id}")
async def get_room(room_id: int, db: AsyncSession = Depends(get_db)):
    """Get details for a specific room."""
    room = await db.get(Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")

    return {
        "id": room.id,
        "name": room.name,
        "description": room.description,
        "house": room.house,
        "floor": room.floor,
        "room_type": room.room_type,
        "beds": room.beds,
        "has_private_bath": room.has_private_bath,
        "has_ocean_view": room.has_ocean_view,
        "has_kitchen_access": room.has_kitchen_access,
        "amenities": room.amenities or [],
        "weekly_base_rent": room.weekly_base_rent,
        "status": room.status.value,
        "photos": room.photos or [],
        "max_occupants": room.max_occupants,
        "available_addons": settings.ADDON_PRICES,
    }


@public_router.get("/pricing")
async def get_pricing():
    """Get full pricing structure and add-on menu."""
    return {
        "weekly_base_rent": settings.WEEKLY_BASE_RENT,
        "addons": settings.ADDON_PRICES,
        "monthly_discount": "~10% on add-on services for monthly stays",
    }


@public_router.post("/inquiries")
async def submit_inquiry(form: InquiryForm, db: AsyncSession = Depends(get_db)):
    """Submit a rental inquiry (public-facing form)."""
    inquiry_data = form.model_dump()
    inquiry_data["check_in"] = str(form.check_in)
    inquiry_data["check_out"] = str(form.check_out)
    inquiry_data["selected_addons"] = [a.model_dump() for a in form.selected_addons]
    inquiry_data["source"] = "website"

    result = await agent.handle_inquiry(db, inquiry_data)

    # Send email (non-blocking, don't fail the request)
    if result["status"] == "inquiry_created":
        try:
            await send_inquiry_response(
                form.email, form.first_name, result["room"], result["message"]
            )
        except Exception:
            pass  # email failure shouldn't block the inquiry

    return result


@public_router.post("/maintenance")
async def submit_maintenance(req: MaintenanceRequestCreate,
                              db: AsyncSession = Depends(get_db)):
    """Submit a maintenance request."""
    response = await agent.handle_maintenance(db, req.model_dump())
    return {"status": "submitted", "message": response}


# ──────────────────────────────────────
# ADMIN ROUTES
# ──────────────────────────────────────

@admin_router.get("/dashboard")
async def dashboard(db: AsyncSession = Depends(get_db)):
    """Get dashboard statistics."""
    rooms = (await db.execute(select(Room))).scalars().all()
    active = (await db.execute(
        select(Booking).where(Booking.status.in_([BookingStatus.ACTIVE, BookingStatus.CONFIRMED]))
    )).scalars().all()
    inquiries = (await db.execute(
        select(Booking).where(Booking.status == BookingStatus.INQUIRY)
    )).scalars().all()

    # Revenue this month
    month_start = date.today().replace(day=1)
    month_payments = (await db.execute(
        select(Payment).where(
            Payment.status == PaymentStatus.PAID,
            Payment.paid_date >= month_start,
        )
    )).scalars().all()
    monthly_revenue = sum(p.amount for p in month_payments)

    # Overdue
    overdue = (await db.execute(
        select(Payment).where(Payment.status == PaymentStatus.OVERDUE)
    )).scalars().all()

    # Upcoming checkouts (next 14 days)
    upcoming_end = date.today() + timedelta(days=14)
    upcoming = (await db.execute(
        select(Booking).where(
            Booking.status == BookingStatus.ACTIVE,
            Booking.check_out <= upcoming_end,
            Booking.check_out >= date.today(),
        )
    )).scalars().all()

    # Maintenance
    open_maintenance = (await db.execute(
        select(MaintenanceRequest).where(MaintenanceRequest.status == "open")
    )).scalars().all()

    total = len(rooms)
    occupied = sum(1 for r in rooms if r.status == RoomStatus.OCCUPIED)

    return {
        "total_rooms": total,
        "occupied_rooms": occupied,
        "available_rooms": sum(1 for r in rooms if r.status == RoomStatus.AVAILABLE),
        "maintenance_rooms": sum(1 for r in rooms if r.status == RoomStatus.MAINTENANCE),
        "occupancy_rate": round(occupied / total * 100, 1) if total else 0,
        "active_bookings": len(active),
        "pending_inquiries": len(inquiries),
        "monthly_revenue": monthly_revenue,
        "overdue_payments": len(overdue),
        "total_overdue": sum(p.amount for p in overdue),
        "upcoming_checkouts": [
            {"booking_id": b.id, "room_id": b.room_id, "check_out": str(b.check_out)}
            for b in upcoming
        ],
        "open_maintenance": len(open_maintenance),
        "pricing": {
            "weekly_base": settings.WEEKLY_BASE_RENT,
            "weekly_total": settings.ESTIMATED_WEEKLY_TOTAL,
            "monthly": settings.MONTHLY_TOTAL,
            "deposit": settings.SECURITY_DEPOSIT,
        },
    }


@admin_router.get("/rooms")
async def admin_list_rooms(db: AsyncSession = Depends(get_db)):
    """List all rooms with their current status."""
    rooms = (await db.execute(select(Room).order_by(Room.id))).scalars().all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "house": r.house,
            "floor": r.floor,
            "status": r.status.value,
            "weekly_base_rent": r.weekly_base_rent,
            "has_ocean_view": r.has_ocean_view,
            "has_private_bath": r.has_private_bath,
            "beds": r.beds,
        }
        for r in rooms
    ]


@admin_router.put("/rooms/{room_id}/status")
async def update_room_status(room_id: int, status: str,
                              db: AsyncSession = Depends(get_db)):
    """Update a room's status."""
    room = await db.get(Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    room.status = RoomStatus(status)
    await db.commit()
    return {"id": room.id, "name": room.name, "status": room.status.value}


@admin_router.get("/bookings")
async def list_bookings(status: Optional[str] = None,
                         db: AsyncSession = Depends(get_db)):
    """List all bookings, optionally filtered by status."""
    query = select(Booking).order_by(Booking.created_at.desc())
    if status:
        query = query.where(Booking.status == BookingStatus(status))
    bookings = (await db.execute(query)).scalars().all()

    results = []
    for b in bookings:
        room = await db.get(Room, b.room_id)
        tenant = await db.get(Tenant, b.tenant_id)
        addons = (await db.execute(
            select(BookingAddOn).where(BookingAddOn.booking_id == b.id)
        )).scalars().all()

        results.append({
            "id": b.id,
            "room": room.name if room else "Unknown",
            "tenant": f"{tenant.first_name} {tenant.last_name}" if tenant else "Unknown",
            "tenant_email": tenant.email if tenant else "",
            "check_in": str(b.check_in),
            "check_out": str(b.check_out),
            "weekly_base_rent": b.weekly_base_rent,
            "weekly_total": b.weekly_total,
            "total_amount": b.total_amount,
            "security_deposit": b.security_deposit,
            "deposit_first_half_paid": b.deposit_first_half_paid,
            "deposit_second_half_paid": b.deposit_second_half_paid,
            "status": b.status.value,
            "source": b.source_platform.value if b.source_platform else "website",
            "addons": [{"label": a.label, "price": a.weekly_price or a.per_trip_price}
                       for a in addons],
            "created_at": b.created_at.isoformat() if b.created_at else None,
        })

    return results


@admin_router.put("/bookings/{booking_id}")
async def update_booking(booking_id: int, status: str,
                          db: AsyncSession = Depends(get_db)):
    """Update a booking's status."""
    booking = await db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    old_status = booking.status
    booking.status = BookingStatus(status)

    # When confirming, generate deposit payment records
    if status == "confirmed" and old_status != BookingStatus.CONFIRMED:
        half_deposit = booking.security_deposit / 2

        # First half due now
        p1 = Payment(
            booking_id=booking.id,
            amount=half_deposit,
            payment_type=PaymentType.DEPOSIT_FIRST_HALF,
            status=PaymentStatus.PENDING,
            due_date=date.today(),
            notes="Security deposit — first half (due at lease signing)",
        )
        db.add(p1)

        # Second half due 7 days before check-in
        due_date_2 = booking.check_in - timedelta(days=7)
        if due_date_2 <= date.today():
            due_date_2 = date.today() + timedelta(days=3)

        p2 = Payment(
            booking_id=booking.id,
            amount=half_deposit,
            payment_type=PaymentType.DEPOSIT_SECOND_HALF,
            status=PaymentStatus.PENDING,
            due_date=due_date_2,
            notes="Security deposit — second half (due before move-in)",
        )
        db.add(p2)

    # When activating, mark room as occupied
    if status == "active":
        room = await db.get(Room, booking.room_id)
        if room:
            room.status = RoomStatus.OCCUPIED

    # When completing, mark room as available
    if status == "completed":
        room = await db.get(Room, booking.room_id)
        if room:
            room.status = RoomStatus.AVAILABLE

    await db.commit()

    # Send confirmation email
    if status == "confirmed":
        tenant = await db.get(Tenant, booking.tenant_id)
        room = await db.get(Room, booking.room_id)
        if tenant and room:
            pricing = {
                "weekly_base_rent": booking.weekly_base_rent,
                "weekly_cleaning_fee": booking.weekly_cleaning_fee,
                "weekly_utility_fee": booking.weekly_utility_fee,
                "weekly_common_area_fee": booking.weekly_common_area_fee,
                "weekly_insurance_fee": booking.weekly_insurance_fee,
                "weekly_total": booking.weekly_total,
            }
            try:
                await send_booking_confirmation(
                    tenant.email, tenant.first_name, room.name,
                    str(booking.check_in), str(booking.check_out), pricing,
                )
            except Exception:
                pass

    return {"id": booking.id, "status": booking.status.value}


@admin_router.get("/tenants")
async def list_tenants(db: AsyncSession = Depends(get_db)):
    """List all tenants."""
    tenants = (await db.execute(
        select(Tenant).order_by(Tenant.created_at.desc())
    )).scalars().all()

    return [
        {
            "id": t.id,
            "name": f"{t.first_name} {t.last_name}",
            "email": t.email,
            "phone": t.phone,
            "employment": t.employment,
            "id_verified": t.id_verified,
            "background_check": t.background_check,
            "source": t.source_platform.value if t.source_platform else "website",
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in tenants
    ]


@admin_router.post("/tenants/{tenant_id}/screen")
async def screen_tenant(tenant_id: int, db: AsyncSession = Depends(get_db)):
    """Run AI tenant screening."""
    return await agent.screen_tenant(db, tenant_id)


@admin_router.get("/payments")
async def list_payments(status: Optional[str] = None,
                         db: AsyncSession = Depends(get_db)):
    """List all payments, optionally filtered by status."""
    query = select(Payment).order_by(Payment.due_date.desc())
    if status:
        query = query.where(Payment.status == PaymentStatus(status))
    payments = (await db.execute(query)).scalars().all()

    return [
        {
            "id": p.id,
            "booking_id": p.booking_id,
            "amount": p.amount,
            "type": p.payment_type.value if p.payment_type else "rent",
            "status": p.status.value,
            "due_date": str(p.due_date),
            "paid_date": str(p.paid_date) if p.paid_date else None,
            "payment_method": p.payment_method,
            "notes": p.notes,
        }
        for p in payments
    ]


@admin_router.post("/payments")
async def record_payment(payment: PaymentCreate, db: AsyncSession = Depends(get_db)):
    """Record a payment."""
    booking = await db.get(Booking, payment.booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    p = Payment(
        booking_id=payment.booking_id,
        amount=payment.amount,
        payment_type=payment.payment_type,
        status=PaymentStatus.PAID,
        due_date=date.today(),
        paid_date=date.today(),
        payment_method=payment.payment_method,
        transaction_ref=payment.transaction_ref,
    )
    db.add(p)

    # Update deposit flags if this is a deposit payment
    if payment.payment_type == PaymentType.DEPOSIT_FIRST_HALF:
        booking.deposit_first_half_paid = True
    elif payment.payment_type == PaymentType.DEPOSIT_SECOND_HALF:
        booking.deposit_second_half_paid = True

    await db.commit()
    return {"id": p.id, "status": "recorded"}


@admin_router.post("/payments/{payment_id}/mark-paid")
async def mark_payment_paid(payment_id: int, payment_method: str = "cash",
                             transaction_ref: str = "",
                             db: AsyncSession = Depends(get_db)):
    """Mark an existing pending/overdue payment as paid."""
    p = await db.get(Payment, payment_id)
    if not p:
        raise HTTPException(status_code=404, detail="Payment not found")

    p.status = PaymentStatus.PAID
    p.paid_date = date.today()
    p.payment_method = payment_method
    p.transaction_ref = transaction_ref

    # Update deposit flags
    booking = await db.get(Booking, p.booking_id)
    if booking and p.payment_type == PaymentType.DEPOSIT_FIRST_HALF:
        booking.deposit_first_half_paid = True
    elif booking and p.payment_type == PaymentType.DEPOSIT_SECOND_HALF:
        booking.deposit_second_half_paid = True

    await db.commit()
    return {"id": p.id, "status": "paid"}


@admin_router.post("/listings/generate")
async def generate_listing(room_id: int, platform: str,
                            db: AsyncSession = Depends(get_db)):
    """Generate a listing for a specific room and platform."""
    content = await agent.generate_listing(db, room_id, platform)
    return {"room_id": room_id, "platform": platform, "content": content}


@admin_router.post("/listings/generate-all")
async def generate_all_listings(room_id: int, db: AsyncSession = Depends(get_db)):
    """Generate listings for all platforms for a room."""
    return await platform_service.generate_all_listings(db, room_id)


@admin_router.get("/listings")
async def list_platform_listings(db: AsyncSession = Depends(get_db)):
    """Get status of all platform listings."""
    return await platform_service.get_listing_status(db)


@admin_router.post("/listings/sync")
async def sync_listings(db: AsyncSession = Depends(get_db)):
    """Check and sync availability across platforms."""
    return await platform_service.sync_availability(db)


@admin_router.post("/agent/chat")
async def agent_chat(msg: ChatMessage, db: AsyncSession = Depends(get_db)):
    """Chat with the AI property management agent."""
    context = {}
    if msg.tenant_id:
        tenant = await db.get(Tenant, msg.tenant_id)
        if tenant:
            context["tenant"] = {
                "name": f"{tenant.first_name} {tenant.last_name}",
                "email": tenant.email,
                "employment": tenant.employment,
            }

    response = await agent.chat(db, msg.message, context)
    return {"response": response}


@admin_router.get("/reports/weekly")
async def weekly_report(db: AsyncSession = Depends(get_db)):
    """Generate a weekly property management report."""
    report = await agent.weekly_report(db)
    return {"report": report}


@admin_router.get("/agent/logs")
async def agent_logs(limit: int = 50, db: AsyncSession = Depends(get_db)):
    """Get recent agent activity logs."""
    logs = (await db.execute(
        select(AgentLog).order_by(AgentLog.created_at.desc()).limit(limit)
    )).scalars().all()

    return [
        {
            "id": l.id,
            "action": l.action,
            "details": l.details,
            "requires_approval": l.requires_approval,
            "approved": l.approved,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@admin_router.get("/maintenance")
async def list_maintenance(status: Optional[str] = None,
                            db: AsyncSession = Depends(get_db)):
    """List maintenance requests."""
    query = select(MaintenanceRequest).order_by(MaintenanceRequest.created_at.desc())
    if status:
        query = query.where(MaintenanceRequest.status == status)
    requests = (await db.execute(query)).scalars().all()

    return [
        {
            "id": r.id,
            "room_id": r.room_id,
            "title": r.title,
            "description": r.description,
            "priority": r.priority,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in requests
    ]
