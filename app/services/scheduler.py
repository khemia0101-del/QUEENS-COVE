"""
Background task scheduler for automated property management tasks.
- Daily: check overdue payments, send reminders
- Weekly: generate owner report, sync platform listings
- On-demand: triggered by booking events
"""

import logging
from datetime import date, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.models.database import async_session
from app.models.models import (
    Booking, Payment, Tenant, BookingStatus, PaymentStatus, PaymentType,
)
from app.services.agent import agent
from app.services.email_service import (
    send_rent_reminder, send_checkin_instructions, send_weekly_report,
)
from app.services.platforms import platform_service

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()


async def check_overdue_payments():
    """Check for overdue payments and send reminders."""
    logger.info("Running overdue payment check...")
    async with async_session() as db:
        today = date.today()
        overdue = (await db.execute(
            select(Payment).where(
                Payment.status == PaymentStatus.PENDING,
                Payment.due_date < today,
            )
        )).scalars().all()

        for payment in overdue:
            payment.status = PaymentStatus.OVERDUE
            await db.commit()

            booking = await db.get(Booking, payment.booking_id)
            if not booking:
                continue
            tenant = await db.get(Tenant, booking.tenant_id)
            if not tenant:
                continue

            reminder = await agent.generate_rent_reminder(db, booking.id)
            await send_rent_reminder(tenant.email, tenant.first_name, reminder)
            logger.info("Sent overdue reminder to %s for booking %d", tenant.email, booking.id)


async def send_checkin_reminders():
    """Send check-in instructions 2 days before arrival."""
    logger.info("Running check-in reminder check...")
    async with async_session() as db:
        target_date = date.today() + timedelta(days=2)
        upcoming = (await db.execute(
            select(Booking).where(
                Booking.check_in == target_date,
                Booking.status.in_([BookingStatus.CONFIRMED, BookingStatus.APPROVED]),
            )
        )).scalars().all()

        for booking in upcoming:
            tenant = await db.get(Tenant, booking.tenant_id)
            if not tenant:
                continue

            instructions = await agent.generate_checkin_instructions(db, booking.id)
            await send_checkin_instructions(tenant.email, tenant.first_name, instructions)
            logger.info("Sent check-in instructions to %s", tenant.email)


async def generate_weekly_report():
    """Generate and send the weekly property report to the owner."""
    logger.info("Generating weekly report...")
    async with async_session() as db:
        report = await agent.weekly_report(db)
        await send_weekly_report(report)
        logger.info("Weekly report sent")


async def sync_platform_listings():
    """Sync availability across all listing platforms."""
    logger.info("Syncing platform listings...")
    async with async_session() as db:
        stale = await platform_service.sync_availability(db)
        if stale:
            logger.info("Found %d stale listings requiring attention", len(stale))
            for item in stale:
                logger.info("  %s on %s: %s (%s)",
                            item["room"], item["platform"], item["action"], item["reason"])
        else:
            logger.info("All listings are in sync")


async def generate_rent_payments():
    """Generate weekly rent payment records for active bookings."""
    logger.info("Generating weekly rent payment records...")
    async with async_session() as db:
        active = (await db.execute(
            select(Booking).where(Booking.status == BookingStatus.ACTIVE)
        )).scalars().all()

        today = date.today()
        for booking in active:
            # Check if a payment already exists for this week
            week_start = today - timedelta(days=today.weekday())
            existing = (await db.execute(
                select(Payment).where(
                    Payment.booking_id == booking.id,
                    Payment.payment_type == PaymentType.RENT,
                    Payment.due_date >= week_start,
                    Payment.due_date < week_start + timedelta(days=7),
                )
            )).scalar_one_or_none()

            if not existing and booking.check_out > today:
                payment = Payment(
                    booking_id=booking.id,
                    amount=booking.weekly_total,
                    payment_type=PaymentType.RENT,
                    status=PaymentStatus.PENDING,
                    due_date=week_start,
                    notes=f"Weekly rent: base ${booking.weekly_base_rent} + fees",
                )
                db.add(payment)

        await db.commit()
        logger.info("Rent payment records generated for %d active bookings", len(active))


def start_scheduler():
    """Start the background task scheduler."""
    # Daily at 9am Hawaii time (HST = UTC-10)
    scheduler.add_job(check_overdue_payments, "cron", hour=19, minute=0, id="overdue_check")
    scheduler.add_job(send_checkin_reminders, "cron", hour=18, minute=0, id="checkin_reminders")
    scheduler.add_job(generate_rent_payments, "cron", day_of_week="mon", hour=18, minute=0,
                      id="rent_generation")

    # Weekly on Sunday at 6pm UTC (8am HST)
    scheduler.add_job(generate_weekly_report, "cron", day_of_week="sun", hour=18, minute=0,
                      id="weekly_report")
    scheduler.add_job(sync_platform_listings, "cron", day_of_week="sun", hour=18, minute=30,
                      id="platform_sync")

    scheduler.start()
    logger.info("Scheduler started with 5 recurring jobs")


def stop_scheduler():
    """Stop the background scheduler."""
    if scheduler.running:
        scheduler.shutdown()
        logger.info("Scheduler stopped")
