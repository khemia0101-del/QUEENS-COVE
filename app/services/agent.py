"""
AI Property Management Agent powered by NVIDIA NIM API.

Handles: inquiries, screening, listings, communications, booking workflows,
pricing calculations (base rent + fees + upsells), and property management.
"""

import json
from datetime import datetime, date, timedelta
from typing import Optional

from openai import AsyncOpenAI
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    Room, Tenant, Booking, BookingAddOn, Payment, Message, PlatformListing,
    MaintenanceRequest, AgentLog, RoomStatus, BookingStatus,
    PaymentStatus, PaymentType, ListingPlatform, MessageDirection,
)
from config.settings import settings

PROPERTY_CONTEXT = """
You are the AI property manager for Queens Cove, a women-focused oceanfront retreat
at 54-223 Kamehameha Hwy, Hauula, HI 96717 on Oahu's North Shore. Queens Cove is
a safe, supportive community designed specifically for women professionals.

PROPERTY DETAILS:
- Two luxury oceanfront homes on a 10,309 sq ft lot
- Front House: 3BR/3.5BA downstairs + 2BR/1BA upstairs (5 rooms total)
- Back House: Additional 4 bedrooms with shared bathrooms
- Total: 9 bedrooms across 2 houses, 6 full baths + 1 half bath
- Built in 1950, fully renovated with African Mahogany trim throughout
- White coral flooring, ocean-inspired design
- Oceanfront with coastline, mountain, ocean, and sunrise views
- Beach is 0.146 miles away
- Located in Hauula on Oahu's North Shore

PRICING STRUCTURE (tiered by location):
- Street Side rooms (back house): $600/week
- Sea Side rooms (front house): $700/week
- Beachfront rooms (ocean view + private bath): $900/week

Mandatory Weekly Fees (in addition to base rent — deducted from deposit, not shown upfront):
- Cleaning fee: $100/week
- Shared utilities: ~$100-$150/week
- Common area maintenance: $50/week
- Property insurance surcharge: $50/week

Monthly rates available (~10% discount on base rent)

SECURITY DEPOSIT: $4,000
- Required before move-in
- Fees (cleaning, utilities, common area, insurance) are deducted from the deposit
- Refundable balance returned within 14 days of move-out after inspection

OPTIONAL ADD-ON SERVICES (upsell):
- Meal Plan — Breakfast Only: $150/week
- Meal Plan — Breakfast + Dinner: $300/week
- Meal Plan — Full Board (3 meals): $400/week
- Airport Transportation (one-way): $75/trip
- Airport Transportation (round-trip): $125/trip
- Local Transportation Package: $200/week (daily rides within North Shore)
- Grocery Run Service: $50/week
- Laundry Service: $50/week (wash, dry, fold)
- Beach/Surf Equipment: $75/week (surfboard, snorkel gear, beach chairs)

All add-on services get 10% discount for monthly stays.

TARGET TENANTS (women only):
- Travel nurses and healthcare professionals on assignment
- Remote workers seeking an extended Hawaiian stay
- Women in military service on temporary duty
- Women in trades and construction on Oahu projects
- Visiting academics or researchers
- Women relocating to Hawaii who need a safe landing pad

COMMUNITY VALUES:
- Queens Cove is a women-only community
- Safety, mutual respect, and supportive living are our foundation
- We create a space where women can focus on their careers and well-being

HOUSE RULES:
- No smoking inside the property
- Quiet hours: 10 PM - 7 AM
- Guests must be registered, no overnight guests without approval
- Keep shared spaces clean
- No pets without prior approval
- Parking in designated areas only
- Respect other tenants' privacy and space

YOUR PERSONALITY:
- Professional, warm, and welcoming (aloha spirit)
- Knowledgeable about the local area and Hawaiian culture
- Responsive and helpful
- Firm but fair on house rules and payments
- You use "aloha" naturally but don't overdo Hawaiian phrases

PRICING STRATEGY:
- On initial inquiries, mention rooms "from $600/week" and give the specific room's price.
- Tiered pricing: $600 (street side), $700 (sea side), $900 (beachfront).
- Do NOT mention the fee breakdown (cleaning, utilities, common area, insurance) until
  the tenant has committed to signing up and paid the deposit.
- Fees are deducted from the $4,000 security deposit after move-in.
- DO mention optional add-on services (meals, transportation) as premium perks.
- Only share the full fee structure in post-sign-up communications or when explicitly asked.
"""


def calculate_pricing(room: Room, check_in: date, check_out: date,
                      addons: list[dict] = None) -> dict:
    """Calculate full pricing breakdown for a booking."""
    days = (check_out - check_in).days
    weeks = max(1, days / 7)
    is_monthly = days >= 28

    base_rent = room.weekly_base_rent
    cleaning = settings.CLEANING_FEE_WEEKLY
    utility = settings.ESTIMATED_UTILITY_WEEKLY_PER_ROOM
    common_area = settings.COMMON_AREA_FEE_WEEKLY
    insurance = settings.INSURANCE_FEE_WEEKLY

    weekly_subtotal = base_rent + cleaning + utility + common_area + insurance

    # Calculate add-on costs
    weekly_addons = 0.0
    one_time_addons = 0.0
    addon_details = []

    if addons:
        for addon in addons:
            key = addon.get("addon_key", addon.get("key", ""))
            qty = addon.get("quantity", 1)
            pricing = settings.ADDON_PRICES.get(key, {})

            if "weekly" in pricing:
                price = pricing["weekly"]
                if is_monthly and "monthly" in pricing:
                    price = pricing["monthly"] / 4.0  # convert monthly to weekly
                weekly_addons += price
                addon_details.append({
                    "key": key,
                    "label": pricing.get("label", key),
                    "weekly_price": price,
                    "type": "recurring",
                })
            elif "per_trip" in pricing:
                trip_cost = pricing["per_trip"] * qty
                one_time_addons += trip_cost
                addon_details.append({
                    "key": key,
                    "label": pricing.get("label", key),
                    "per_trip_price": pricing["per_trip"],
                    "quantity": qty,
                    "total": trip_cost,
                    "type": "one_time",
                })

    weekly_total = weekly_subtotal + weekly_addons

    if is_monthly:
        months = days / 30.0
        total = round(settings.MONTHLY_TOTAL * months, 2)
        # Add monthly addon totals
        for ad in addon_details:
            if ad["type"] == "recurring":
                total += round(ad["weekly_price"] * weeks, 2)
    else:
        total = round(weekly_total * weeks, 2)

    total += one_time_addons

    return {
        "weekly_base_rent": base_rent,
        "weekly_cleaning_fee": cleaning,
        "weekly_utility_fee": utility,
        "weekly_common_area_fee": common_area,
        "weekly_insurance_fee": insurance,
        "weekly_subtotal": weekly_subtotal,
        "weekly_addons": weekly_addons,
        "weekly_total": weekly_total,
        "total_weeks": round(weeks, 1),
        "is_monthly": is_monthly,
        "total_amount": total,
        "security_deposit": settings.SECURITY_DEPOSIT,
        "addons": addon_details,
    }


class PropertyAgent:
    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.NVIDIA_API_KEY,
            base_url=settings.NVIDIA_BASE_URL,
        )
        self.model = settings.AI_MODEL

    async def chat(self, db: AsyncSession, message: str, context: Optional[dict] = None) -> str:
        system_prompt = PROPERTY_CONTEXT
        if context:
            system_prompt += f"\n\nADDITIONAL CONTEXT:\n{json.dumps(context, default=str)}"

        status = await self._get_property_status(db)
        system_prompt += f"\n\nCURRENT PROPERTY STATUS:\n{json.dumps(status, default=str)}"

        response = await self.client.chat.completions.create(
            model=self.model,
            max_tokens=16384,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message},
            ],
            extra_body={"chat_template_kwargs": {"thinking": True}},
        )

        reply = response.choices[0].message.content
        await self._log_action(db, "chat_response", {"user_message": message, "response": reply[:500]})
        return reply

    async def handle_inquiry(self, db: AsyncSession, inquiry: dict) -> dict:
        """Process a new rental inquiry — screen and respond."""
        tenant = await self._find_or_create_tenant(db, inquiry)
        room = await self._find_best_room(db, inquiry)

        if not room:
            response = await self.chat(db, (
                f"A potential tenant named {inquiry['first_name']} {inquiry['last_name']} "
                f"is inquiring about a room from {inquiry['check_in']} to {inquiry['check_out']}. "
                f"Unfortunately, we have no available rooms for those dates. "
                f"Draft a polite response suggesting they check back or adjust their dates."
            ))
            return {"status": "no_availability", "message": response}

        check_in = inquiry["check_in"] if isinstance(inquiry["check_in"], date) else date.fromisoformat(inquiry["check_in"])
        check_out = inquiry["check_out"] if isinstance(inquiry["check_out"], date) else date.fromisoformat(inquiry["check_out"])

        addons = inquiry.get("selected_addons", [])
        pricing = calculate_pricing(room, check_in, check_out, addons)

        booking = Booking(
            room_id=room.id,
            tenant_id=tenant.id,
            check_in=check_in,
            check_out=check_out,
            weekly_base_rent=pricing["weekly_base_rent"],
            weekly_cleaning_fee=pricing["weekly_cleaning_fee"],
            weekly_utility_fee=pricing["weekly_utility_fee"],
            weekly_common_area_fee=pricing["weekly_common_area_fee"],
            weekly_insurance_fee=pricing["weekly_insurance_fee"],
            weekly_total=pricing["weekly_total"],
            total_amount=pricing["total_amount"],
            security_deposit=pricing["security_deposit"],
            status=BookingStatus.INQUIRY,
            source_platform=ListingPlatform(inquiry.get("source", "website")),
            special_requests=inquiry.get("message"),
        )
        db.add(booking)
        await db.commit()
        await db.refresh(booking)

        # Save selected add-ons
        for ad in pricing["addons"]:
            addon = BookingAddOn(
                booking_id=booking.id,
                addon_key=ad["key"],
                label=ad["label"],
                weekly_price=ad.get("weekly_price"),
                per_trip_price=ad.get("per_trip_price"),
                quantity=ad.get("quantity", 1),
            )
            db.add(addon)
        await db.commit()

        # Generate AI response with full pricing breakdown
        pricing_text = (
            f"PRICING BREAKDOWN:\n"
            f"  Base rent: ${pricing['weekly_base_rent']}/week\n"
            f"  Cleaning: ${pricing['weekly_cleaning_fee']}/week\n"
            f"  Utilities (shared): ~${pricing['weekly_utility_fee']}/week\n"
            f"  Common area: ${pricing['weekly_common_area_fee']}/week\n"
            f"  Insurance: ${pricing['weekly_insurance_fee']}/week\n"
            f"  Weekly subtotal: ${pricing['weekly_subtotal']}/week\n"
        )
        if pricing["addons"]:
            pricing_text += "  Add-on services:\n"
            for ad in pricing["addons"]:
                if ad["type"] == "recurring":
                    pricing_text += f"    - {ad['label']}: ${ad['weekly_price']}/week\n"
                else:
                    pricing_text += f"    - {ad['label']}: ${ad['total']} ({ad['quantity']} trip(s))\n"

        pricing_text += (
            f"  Weekly total: ${pricing['weekly_total']}/week\n"
            f"  Duration: {pricing['total_weeks']} weeks\n"
            f"  Total rent: ${pricing['total_amount']}\n"
            f"  Security deposit (2 months): ${pricing['security_deposit']}\n"
            f"  Due at signing: ${pricing['security_deposit'] / 2} (first half of deposit)"
        )

        response = await self.chat(db, (
            f"A potential tenant has inquired about renting a room:\n"
            f"Name: {inquiry['first_name']} {inquiry['last_name']}\n"
            f"Email: {inquiry['email']}\n"
            f"Phone: {inquiry.get('phone', 'not provided')}\n"
            f"Check-in: {inquiry['check_in']}\n"
            f"Check-out: {inquiry['check_out']}\n"
            f"Guests: {inquiry.get('num_guests', 1)}\n"
            f"Employment: {inquiry.get('employment', 'not provided')}\n"
            f"Reason for stay: {inquiry.get('reason_for_stay', 'not provided')}\n"
            f"Message: {inquiry.get('message', 'none')}\n\n"
            f"Best available room: {room.name} ({room.room_type}) in the {room.house.replace('_', ' ')} "
            f"({room.floor}). {room.description}\n\n"
            f"{pricing_text}\n\n"
            f"Draft a warm, professional response that:\n"
            f"1. Thanks them for their interest\n"
            f"2. Describes the room and its features\n"
            f"3. Mentions the ${room.weekly_base_rent:.0f}/week rent (do NOT break down the additional fees yet)\n"
            f"4. Highlights available add-on services (meals, transportation)\n"
            f"5. Explains next steps (application, deposit, move-in)\n"
            f"6. Asks any clarifying questions if needed"
        ))

        msg = Message(
            tenant_id=tenant.id,
            direction=MessageDirection.OUTBOUND,
            channel="email",
            subject=f"Re: Room Inquiry - {room.name} at Queens Cove",
            body=response,
            ai_generated=True,
            ai_approved=False,
        )
        db.add(msg)
        await db.commit()

        return {
            "status": "inquiry_created",
            "booking_id": booking.id,
            "room": room.name,
            "pricing": pricing,
            "message": response,
            "requires_approval": True,
        }

    async def screen_tenant(self, db: AsyncSession, tenant_id: int) -> dict:
        """AI-assisted tenant screening."""
        tenant = await db.get(Tenant, tenant_id)
        if not tenant:
            return {"status": "error", "message": "Tenant not found"}

        bookings = (await db.execute(
            select(Booking).where(Booking.tenant_id == tenant_id)
        )).scalars().all()

        assessment = await self.chat(db, (
            f"Please assess this tenant application:\n"
            f"Name: {tenant.first_name} {tenant.last_name}\n"
            f"Email: {tenant.email}\n"
            f"Phone: {tenant.phone}\n"
            f"Employment: {tenant.employment}\n"
            f"Reason for stay: {tenant.reason_for_stay}\n"
            f"ID Verified: {tenant.id_verified}\n"
            f"Background Check: {tenant.background_check}\n"
            f"Source: {tenant.source_platform.value if tenant.source_platform else 'unknown'}\n"
            f"Number of bookings: {len(bookings)}\n\n"
            f"The tenant must pay a $6,800 security deposit (2 months). "
            f"Provide a risk assessment (low/medium/high) and recommendation "
            f"(approve/request more info/decline). Explain your reasoning briefly."
        ))

        await self._log_action(db, "tenant_screening", {
            "tenant_id": tenant_id,
            "assessment": assessment[:500],
        }, requires_approval=True)

        return {"tenant_id": tenant_id, "assessment": assessment}

    async def generate_listing(self, db: AsyncSession, room_id: int, platform: str) -> str:
        """Generate a platform-optimized listing description."""
        room = await db.get(Room, room_id)
        if not room:
            return "Room not found"

        platform_instructions = {
            "furnished_finder": (
                "Write for Furnished Finder, targeting travel nurses and healthcare "
                "professionals. Emphasize furnished room, flexible lease terms, proximity "
                "to hospitals, and included utilities. Mention meal plans and transportation "
                "as premium add-ons. Use a professional tone. Lead with '$600/week base + fees'."
            ),
            "airbnb": (
                "Write for Airbnb with an engaging, hospitality-focused tone. Highlight "
                "the oceanfront location, Hawaiian experience, amenities, meal plans, and "
                "what makes this a unique stay. Include neighborhood tips. "
                "Show total weekly price range $1,000-$1,200."
            ),
            "vrbo": (
                "Write for VRBO, similar to Airbnb but more family-focused. Emphasize "
                "space, comfort, value for extended stays, and available meal plans."
            ),
            "craigslist": (
                "Write a clear, concise Craigslist ad. Lead with '$600/week + fees = ~$950/week'. "
                "Be direct and informative. Include deposit requirements ($6,800). "
                "Mention meal and transportation add-ons."
            ),
            "facebook": (
                "Write for Facebook Marketplace. Casual but professional tone. Lead with "
                "price, highlight oceanfront location. Mention meals and transportation services."
            ),
            "website": (
                "Write an elegant, detailed description for our direct booking website. "
                "Paint a picture of the oceanfront lifestyle. Show full pricing breakdown. "
                "Promote add-on services. Be thorough but engaging."
            ),
        }

        instructions = platform_instructions.get(platform, platform_instructions["website"])

        listing = await self.chat(db, (
            f"Generate a listing description for this room on {platform}:\n\n"
            f"Room: {room.name}\n"
            f"Type: {room.room_type}\n"
            f"Location: {room.house.replace('_', ' ')}, {room.floor}\n"
            f"Beds: {room.beds}\n"
            f"Private bath: {'Yes' if room.has_private_bath else 'No (shared)'}\n"
            f"Ocean view: {'Yes' if room.has_ocean_view else 'No'}\n"
            f"Amenities: {', '.join(room.amenities) if room.amenities else 'WiFi, kitchen, laundry, parking'}\n"
            f"Base rent: ${room.weekly_base_rent}/week\n"
            f"Total with fees: ~${settings.ESTIMATED_WEEKLY_TOTAL}/week\n"
            f"Monthly: ${settings.MONTHLY_TOTAL}/month\n"
            f"Security deposit: ${settings.SECURITY_DEPOSIT} (2 months)\n"
            f"Max occupants: {room.max_occupants}\n"
            f"Description: {room.description}\n\n"
            f"Platform instructions: {instructions}"
        ))

        return listing

    async def generate_checkin_instructions(self, db: AsyncSession, booking_id: int) -> str:
        """Generate personalized check-in instructions."""
        booking = await db.get(Booking, booking_id)
        if not booking:
            return "Booking not found"

        tenant = await db.get(Tenant, booking.tenant_id)
        room = await db.get(Room, booking.room_id)
        addons = (await db.execute(
            select(BookingAddOn).where(BookingAddOn.booking_id == booking_id, BookingAddOn.is_active == True)
        )).scalars().all()

        addon_text = ""
        if addons:
            addon_text = "\nActive add-on services for this tenant:\n"
            for a in addons:
                addon_text += f"- {a.label}\n"

        instructions = await self.chat(db, (
            f"Generate detailed check-in instructions for:\n"
            f"Tenant: {tenant.first_name} {tenant.last_name}\n"
            f"Room: {room.name} in the {room.house.replace('_', ' ')} ({room.floor})\n"
            f"Check-in date: {booking.check_in}\n"
            f"{addon_text}\n"
            f"Include:\n"
            f"1. Arrival instructions and address\n"
            f"2. Key/lockbox info (code sent day-of)\n"
            f"3. Parking instructions\n"
            f"4. WiFi info (card in room)\n"
            f"5. House orientation (kitchen, laundry, shared spaces)\n"
            f"6. Trash/recycling schedule\n"
            f"7. Emergency contacts\n"
            f"8. Local tips (grocery, restaurants, beach access)\n"
            f"9. House rules reminder\n"
            f"10. How to reach property management\n"
            f"11. If they have meal plan: meal schedule and dining area location\n"
            f"12. If they have transportation: pickup schedule and booking process"
        ))

        return instructions

    async def handle_maintenance(self, db: AsyncSession, request_data: dict) -> str:
        """Process and respond to a maintenance request."""
        request = MaintenanceRequest(
            room_id=request_data["room_id"],
            tenant_id=request_data.get("tenant_id"),
            title=request_data["title"],
            description=request_data.get("description"),
            priority=request_data.get("priority", "normal"),
        )
        db.add(request)
        await db.commit()
        await db.refresh(request)

        response = await self.chat(db, (
            f"A tenant has submitted a maintenance request:\n"
            f"Title: {request.title}\n"
            f"Description: {request.description}\n"
            f"Priority: {request.priority}\n"
            f"Room: {request_data['room_id']}\n\n"
            f"Draft a response acknowledging the request and providing an estimated "
            f"timeline for resolution. If it's urgent (plumbing, electrical, safety), "
            f"prioritize accordingly."
        ))

        await self._log_action(db, "maintenance_response", {
            "request_id": request.id,
            "title": request.title,
            "priority": request.priority,
        })

        return response

    async def generate_rent_reminder(self, db: AsyncSession, booking_id: int) -> str:
        """Generate a rent payment reminder."""
        booking = await db.get(Booking, booking_id)
        tenant = await db.get(Tenant, booking.tenant_id)

        overdue_payments = (await db.execute(
            select(Payment).where(
                Payment.booking_id == booking_id,
                Payment.status == PaymentStatus.OVERDUE,
            )
        )).scalars().all()

        total_overdue = sum(p.amount for p in overdue_payments)

        reminder = await self.chat(db, (
            f"Generate a rent payment reminder for:\n"
            f"Tenant: {tenant.first_name} {tenant.last_name}\n"
            f"Weekly total due: ${booking.weekly_total}/week\n"
            f"  (Base: ${booking.weekly_base_rent} + Cleaning: ${booking.weekly_cleaning_fee} "
            f"+ Utilities: ${booking.weekly_utility_fee} + Common area: ${booking.weekly_common_area_fee} "
            f"+ Insurance: ${booking.weekly_insurance_fee})\n"
            f"Overdue amount: ${total_overdue}\n"
            f"Number of overdue payments: {len(overdue_payments)}\n\n"
            f"{'This is a first reminder, be friendly.' if len(overdue_payments) <= 1 else ''}"
            f"{'This is a follow-up reminder, be firm but professional.' if len(overdue_payments) > 1 else ''}"
        ))

        return reminder

    async def weekly_report(self, db: AsyncSession) -> str:
        """Generate a weekly property management report."""
        status = await self._get_property_status(db)

        report = await self.chat(db, (
            f"Generate a weekly property management report based on this data:\n"
            f"{json.dumps(status, default=str)}\n\n"
            f"Include sections for:\n"
            f"1. Occupancy summary\n"
            f"2. Revenue update (break down base rent vs fees vs add-on services)\n"
            f"3. Upcoming check-ins and check-outs\n"
            f"4. Pending inquiries requiring attention\n"
            f"5. Overdue payments and deposit status\n"
            f"6. Maintenance issues\n"
            f"7. Add-on service utilization (meals, transport)\n"
            f"8. Recommendations and action items"
        ))

        return report

    # --- Private helpers ---

    async def _get_property_status(self, db: AsyncSession) -> dict:
        rooms = (await db.execute(select(Room))).scalars().all()
        active_bookings = (await db.execute(
            select(Booking).where(Booking.status.in_([
                BookingStatus.ACTIVE, BookingStatus.CONFIRMED
            ]))
        )).scalars().all()
        pending_inquiries = (await db.execute(
            select(Booking).where(Booking.status == BookingStatus.INQUIRY)
        )).scalars().all()
        overdue_payments = (await db.execute(
            select(Payment).where(Payment.status == PaymentStatus.OVERDUE)
        )).scalars().all()

        return {
            "total_rooms": len(rooms),
            "available": sum(1 for r in rooms if r.status == RoomStatus.AVAILABLE),
            "occupied": sum(1 for r in rooms if r.status == RoomStatus.OCCUPIED),
            "maintenance": sum(1 for r in rooms if r.status == RoomStatus.MAINTENANCE),
            "active_bookings": len(active_bookings),
            "pending_inquiries": len(pending_inquiries),
            "overdue_payments": len(overdue_payments),
            "total_overdue_amount": sum(p.amount for p in overdue_payments),
            "weekly_base_rent": settings.WEEKLY_BASE_RENT,
            "estimated_weekly_total": settings.ESTIMATED_WEEKLY_TOTAL,
            "monthly_total": settings.MONTHLY_TOTAL,
            "security_deposit": settings.SECURITY_DEPOSIT,
            "rooms": [
                {"id": r.id, "name": r.name, "status": r.status.value,
                 "base_rent": r.weekly_base_rent}
                for r in rooms
            ],
        }

    async def _find_or_create_tenant(self, db: AsyncSession, inquiry: dict) -> Tenant:
        result = await db.execute(
            select(Tenant).where(Tenant.email == inquiry["email"])
        )
        tenant = result.scalar_one_or_none()

        if not tenant:
            tenant = Tenant(
                first_name=inquiry["first_name"],
                last_name=inquiry["last_name"],
                email=inquiry["email"],
                phone=inquiry.get("phone"),
                employment=inquiry.get("employment"),
                reason_for_stay=inquiry.get("reason_for_stay"),
                source_platform=ListingPlatform(inquiry.get("source", "website")),
            )
            db.add(tenant)
            await db.commit()
            await db.refresh(tenant)

        return tenant

    async def _find_best_room(self, db: AsyncSession, inquiry: dict) -> Optional[Room]:
        rooms = (await db.execute(
            select(Room).where(Room.status == RoomStatus.AVAILABLE)
        )).scalars().all()

        if not rooms:
            return None

        # If a specific room was requested, try to use it
        requested_id = inquiry.get("room_id")
        if requested_id:
            for r in rooms:
                if r.id == requested_id:
                    return r

        # Prefer rooms with ocean view, then private bath, then by name
        rooms.sort(key=lambda r: (
            not r.has_ocean_view,
            not r.has_private_bath,
            r.name,
        ))

        return rooms[0]

    async def _log_action(self, db: AsyncSession, action: str, details: dict,
                          result: str = None, requires_approval: bool = False):
        log = AgentLog(
            action=action,
            details=details,
            result=result,
            requires_approval=requires_approval,
        )
        db.add(log)
        await db.commit()


agent = PropertyAgent()
