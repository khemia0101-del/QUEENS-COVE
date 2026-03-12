import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    APP_NAME = "Queens Cove"
    APP_DESCRIPTION = "A women-focused oceanfront retreat on Oahu's North Shore"

    # Property details
    PROPERTY_ADDRESS = "54-223 Kamehameha Hwy, Hauula, HI 96717"
    PROPERTY_NAME = "Queens Cove"

    # Pricing — tiered base rent
    WEEKLY_BASE_RENT = 600  # starting price (street side / back house)
    WEEKLY_RENT_SEASIDE = 700  # front house (sea side)
    WEEKLY_RENT_BEACHFRONT = 900  # beachfront rooms (ocean view + private bath)
    MONTHLY_BASE_RENT = 2160  # ~$600 * 4 * 0.9 (street side monthly)

    # Mandatory weekly fees
    CLEANING_FEE_WEEKLY = 100
    COMMON_AREA_FEE_WEEKLY = 50
    INSURANCE_FEE_WEEKLY = 50
    # Utilities are dynamic: split among occupied rooms
    ESTIMATED_UTILITY_WEEKLY_PER_ROOM = 125  # ~$100-150, estimated midpoint

    # Total weekly estimate (base + fees)
    ESTIMATED_WEEKLY_TOTAL = (
        WEEKLY_BASE_RENT + CLEANING_FEE_WEEKLY + COMMON_AREA_FEE_WEEKLY
        + INSURANCE_FEE_WEEKLY + ESTIMATED_UTILITY_WEEKLY_PER_ROOM
    )  # ~$925

    # Monthly total (with discount)
    MONTHLY_TOTAL = 3400  # base + all fees, monthly discounted rate

    # Security deposit
    SECURITY_DEPOSIT = 4000

    MIN_STAY_WEEKS = 1

    # Upsell add-on pricing (weekly unless noted)
    ADDON_PRICES = {
        "meal_breakfast": {"weekly": 150, "monthly": 540, "label": "Meal Plan — Breakfast Only"},
        "meal_half_board": {"weekly": 300, "monthly": 1080, "label": "Meal Plan — Breakfast + Dinner"},
        "meal_full_board": {"weekly": 400, "monthly": 1440, "label": "Meal Plan — Full Board"},
        "airport_oneway": {"per_trip": 75, "label": "Airport Transportation (one-way)"},
        "airport_roundtrip": {"per_trip": 125, "label": "Airport Transportation (round-trip)"},
        "transport_local": {"weekly": 200, "monthly": 720, "label": "Local Transportation Package"},
        "grocery_run": {"weekly": 50, "monthly": 180, "label": "Grocery Run Service"},
        "laundry_service": {"weekly": 50, "monthly": 180, "label": "Laundry Service"},
        "beach_equipment": {"weekly": 75, "monthly": 270, "label": "Beach/Surf Equipment"},
    }

    # Database
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./hauula.db")

    # AI API (NVIDIA NIM — OpenAI-compatible)
    NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
    NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
    AI_MODEL = os.getenv("AI_MODEL", "meta/llama-3.1-70b-instruct")

    # Email
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    FROM_EMAIL = os.getenv("FROM_EMAIL", "bookings@queenscove.com")

    # Admin
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
    SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-production")

    # Contact
    PHONE = os.getenv("CONTACT_PHONE", "")
    OWNER_EMAIL = os.getenv("OWNER_EMAIL", "")


settings = Settings()
