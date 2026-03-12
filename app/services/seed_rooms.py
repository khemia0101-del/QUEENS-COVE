"""
Seed the database with all 9 rooms configured for Queens Cove.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.models import Room, RoomStatus

ROOMS = [
    # Front House — Downstairs
    {
        "name": "Ocean Master Suite",
        "weekly_base_rent": 900.0,
        "description": (
            "The crown jewel of Queens Cove. This spacious master suite "
            "features a queen bed with premium linens, private en-suite bathroom with "
            "walk-in shower, and floor-to-ceiling windows framing panoramic ocean views. "
            "African Mahogany trim throughout, white coral flooring, and direct access "
            "to the lanai where you can watch the sunrise over the Pacific."
        ),
        "house": "front_house",
        "floor": "downstairs",
        "room_type": "master",
        "beds": "1 Queen",
        "has_private_bath": True,
        "has_ocean_view": True,
        "amenities": ["wifi", "ac", "parking", "ocean_view", "private_bath",
                       "kitchen_access", "laundry", "lanai_access"],
        "max_occupants": 2,
    },
    {
        "name": "Coral Room",
        "weekly_base_rent": 900.0,
        "description": (
            "A beautiful oceanfront room with its own private bathroom. Decorated in "
            "warm coral tones that complement the white coral flooring and African Mahogany "
            "trim. Queen bed with quality linens, ocean views, and natural light throughout "
            "the day. Steps from the shared kitchen and living area."
        ),
        "house": "front_house",
        "floor": "downstairs",
        "room_type": "standard",
        "beds": "1 Queen",
        "has_private_bath": True,
        "has_ocean_view": True,
        "amenities": ["wifi", "ac", "parking", "ocean_view", "private_bath",
                       "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    {
        "name": "Mahogany Room",
        "weekly_base_rent": 700.0,
        "description": (
            "Named for the stunning African Mahogany woodwork that wraps this room, "
            "the Mahogany Room offers a full-size bed in a cozy, garden-facing setting. "
            "Shared bathroom just steps away. Access to the full kitchen and all common "
            "areas. A perfect choice for a single professional or someone who prefers "
            "a quieter garden view."
        ),
        "house": "front_house",
        "floor": "downstairs",
        "room_type": "standard",
        "beds": "1 Full",
        "has_private_bath": False,
        "has_ocean_view": False,
        "amenities": ["wifi", "ac", "parking", "garden_view", "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    # Front House — Upstairs
    {
        "name": "Sunrise Suite",
        "weekly_base_rent": 700.0,
        "description": (
            "Wake up to breathtaking sunrises over the Pacific from this upstairs suite. "
            "Queen bed with ocean and sunrise views. Shared bathroom on the upper floor. "
            "The elevated vantage point offers stunning coastline panoramas and cooling "
            "tradewind breezes. African Mahogany trim and coral flooring continue the "
            "oceanfront aesthetic."
        ),
        "house": "front_house",
        "floor": "upstairs",
        "room_type": "standard",
        "beds": "1 Queen",
        "has_private_bath": False,
        "has_ocean_view": True,
        "amenities": ["wifi", "ac", "parking", "ocean_view", "sunrise_view",
                       "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    {
        "name": "Tradewind Room",
        "weekly_base_rent": 700.0,
        "description": (
            "Perched on the upper floor with mountain views toward the Ko'olau Range. "
            "Two twin beds make this room ideal for a single professional or a pair of "
            "friends. Catch the tradewind breezes from the upstairs windows. Shared "
            "bathroom, full kitchen and laundry access downstairs."
        ),
        "house": "front_house",
        "floor": "upstairs",
        "room_type": "standard",
        "beds": "2 Twin",
        "has_private_bath": False,
        "has_ocean_view": False,
        "amenities": ["wifi", "ac", "parking", "mountain_view", "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    # Back House
    {
        "name": "Plumeria Room",
        "weekly_base_rent": 600.0,
        "description": (
            "A comfortable room in the back house, named after Hawaii's beloved plumeria "
            "flower. Queen bed, shared bathroom, and access to the back house kitchen and "
            "common areas. Quieter setting with garden surroundings. Walking distance to "
            "the beach."
        ),
        "house": "back_house",
        "floor": "ground",
        "room_type": "standard",
        "beds": "1 Queen",
        "has_private_bath": False,
        "has_ocean_view": False,
        "amenities": ["wifi", "ac", "parking", "garden_view", "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    {
        "name": "Hibiscus Room",
        "weekly_base_rent": 600.0,
        "description": (
            "Named for Hawaii's state flower, the Hibiscus Room is a charming space "
            "in the back house with a full-size bed. Shared bathroom, kitchen access, "
            "and a peaceful garden setting. Great for someone who values quiet and "
            "privacy while still being steps from the ocean."
        ),
        "house": "back_house",
        "floor": "ground",
        "room_type": "standard",
        "beds": "1 Full",
        "has_private_bath": False,
        "has_ocean_view": False,
        "amenities": ["wifi", "ac", "parking", "garden_view", "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    {
        "name": "Kukui Room",
        "weekly_base_rent": 600.0,
        "description": (
            "The Kukui Room (named for Hawaii's state tree) features two twin beds, "
            "perfect for a single professional who likes extra space or two friends "
            "sharing. Located in the back house with shared bathroom and full "
            "kitchen access. Quiet garden setting."
        ),
        "house": "back_house",
        "floor": "ground",
        "room_type": "standard",
        "beds": "2 Twin",
        "has_private_bath": False,
        "has_ocean_view": False,
        "amenities": ["wifi", "ac", "parking", "garden_view", "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
    {
        "name": "Hala Room",
        "weekly_base_rent": 600.0,
        "description": (
            "Named for the native hala tree, this cozy back house room offers a "
            "full-size bed in a peaceful garden setting. Shared bathroom and kitchen "
            "access. The hala tree's pandanus leaves once wove Hawaiian mats — "
            "this room weaves comfort and culture into your Hawaiian stay."
        ),
        "house": "back_house",
        "floor": "ground",
        "room_type": "standard",
        "beds": "1 Full",
        "has_private_bath": False,
        "has_ocean_view": False,
        "amenities": ["wifi", "ac", "parking", "garden_view", "kitchen_access", "laundry"],
        "max_occupants": 2,
    },
]


async def seed_rooms(db: AsyncSession):
    """Seed all 9 rooms if they don't already exist."""
    existing = (await db.execute(select(Room))).scalars().all()
    if existing:
        return f"Rooms already seeded ({len(existing)} rooms exist)"

    for room_data in ROOMS:
        weekly = room_data.get("weekly_base_rent", 600.0)
        room = Room(
            monthly_base_rent=round(weekly * 4 * 0.9, 2),
            status=RoomStatus.AVAILABLE,
            photos=[],
            **room_data,
        )
        db.add(room)

    await db.commit()
    return f"Seeded {len(ROOMS)} rooms successfully"
