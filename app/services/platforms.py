"""
Platform integration service for generating and managing listings
across Furnished Finder, Airbnb, VRBO, Craigslist, and Facebook.

Since most platforms don't offer open APIs for individual landlords,
this service generates platform-optimized content that can be
copy-pasted or manually posted, and tracks listing status.
"""

from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import Room, PlatformListing, RoomStatus, ListingPlatform
from app.services.agent import agent


class PlatformManager:
    """Base class for platform-specific listing management."""

    platform: ListingPlatform = ListingPlatform.WEBSITE

    async def generate_listing_content(self, db: AsyncSession, room_id: int) -> dict:
        """Generate platform-optimized listing content."""
        content = await agent.generate_listing(db, room_id, self.platform.value)
        return {
            "platform": self.platform.value,
            "room_id": room_id,
            "content": content,
            "generated_at": datetime.utcnow().isoformat(),
        }

    async def save_listing(self, db: AsyncSession, room_id: int,
                           listing_url: str = None, external_id: str = None,
                           listing_data: dict = None) -> PlatformListing:
        """Save or update a platform listing record."""
        result = await db.execute(
            select(PlatformListing).where(
                PlatformListing.room_id == room_id,
                PlatformListing.platform == self.platform,
            )
        )
        listing = result.scalar_one_or_none()

        if listing:
            listing.listing_url = listing_url or listing.listing_url
            listing.external_listing_id = external_id or listing.external_listing_id
            listing.listing_data = listing_data or listing.listing_data
            listing.last_synced = datetime.utcnow()
            listing.is_active = True
        else:
            listing = PlatformListing(
                room_id=room_id,
                platform=self.platform,
                listing_url=listing_url,
                external_listing_id=external_id,
                listing_data=listing_data,
                last_synced=datetime.utcnow(),
            )
            db.add(listing)

        await db.commit()
        await db.refresh(listing)
        return listing

    async def deactivate_listing(self, db: AsyncSession, room_id: int):
        """Mark a listing as inactive (room no longer available)."""
        result = await db.execute(
            select(PlatformListing).where(
                PlatformListing.room_id == room_id,
                PlatformListing.platform == self.platform,
            )
        )
        listing = result.scalar_one_or_none()
        if listing:
            listing.is_active = False
            await db.commit()


class FurnishedFinderManager(PlatformManager):
    platform = ListingPlatform.FURNISHED_FINDER


class AirbnbManager(PlatformManager):
    platform = ListingPlatform.AIRBNB


class VRBOManager(PlatformManager):
    platform = ListingPlatform.VRBO


class CraigslistManager(PlatformManager):
    platform = ListingPlatform.CRAIGSLIST


class FacebookManager(PlatformManager):
    platform = ListingPlatform.FACEBOOK


class PlatformSyncService:
    """Coordinates listings across all platforms."""

    def __init__(self):
        self.managers = {
            "furnished_finder": FurnishedFinderManager(),
            "airbnb": AirbnbManager(),
            "vrbo": VRBOManager(),
            "craigslist": CraigslistManager(),
            "facebook": FacebookManager(),
        }

    async def generate_all_listings(self, db: AsyncSession, room_id: int) -> dict:
        """Generate listing content for all platforms for a given room."""
        results = {}
        for name, manager in self.managers.items():
            results[name] = await manager.generate_listing_content(db, room_id)
        return results

    async def sync_availability(self, db: AsyncSession):
        """Check all rooms and flag listings that need updating."""
        rooms = (await db.execute(select(Room))).scalars().all()
        stale_listings = []

        for room in rooms:
            listings = (await db.execute(
                select(PlatformListing).where(
                    PlatformListing.room_id == room.id,
                    PlatformListing.is_active == True,
                )
            )).scalars().all()

            for listing in listings:
                if room.status != RoomStatus.AVAILABLE and listing.is_active:
                    stale_listings.append({
                        "room": room.name,
                        "platform": listing.platform.value,
                        "action": "deactivate",
                        "reason": f"Room status is {room.status.value}",
                    })
                elif room.status == RoomStatus.AVAILABLE and not listing.is_active:
                    stale_listings.append({
                        "room": room.name,
                        "platform": listing.platform.value,
                        "action": "reactivate",
                        "reason": "Room is available again",
                    })

        return stale_listings

    async def get_listing_status(self, db: AsyncSession) -> list[dict]:
        """Get status of all platform listings."""
        listings = (await db.execute(
            select(PlatformListing).order_by(PlatformListing.room_id)
        )).scalars().all()

        return [
            {
                "id": l.id,
                "room_id": l.room_id,
                "platform": l.platform.value,
                "url": l.listing_url,
                "active": l.is_active,
                "last_synced": l.last_synced.isoformat() if l.last_synced else None,
            }
            for l in listings
        ]


platform_service = PlatformSyncService()
