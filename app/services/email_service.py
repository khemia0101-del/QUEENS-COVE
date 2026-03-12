"""
Email communication engine for tenant notifications,
booking confirmations, rent reminders, and owner reports.
"""

import logging
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

import aiosmtplib
from jinja2 import Environment, FileSystemLoader, select_autoescape

from config.settings import settings

logger = logging.getLogger(__name__)

# Load email templates
template_env = Environment(
    loader=FileSystemLoader("app/templates/email"),
    autoescape=select_autoescape(["html"]),
)


async def send_email(to_email: str, subject: str, html_body: str,
                     text_body: Optional[str] = None) -> bool:
    """Send an email via SMTP."""
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        logger.warning("SMTP not configured — email not sent to %s: %s", to_email, subject)
        return False

    msg = MIMEMultipart("alternative")
    msg["From"] = settings.FROM_EMAIL
    msg["To"] = to_email
    msg["Subject"] = subject

    if text_body:
        msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USER,
            password=settings.SMTP_PASSWORD,
            start_tls=True,
        )
        logger.info("Email sent to %s: %s", to_email, subject)
        return True
    except Exception as e:
        logger.error("Failed to send email to %s: %s", to_email, e)
        return False


async def send_inquiry_response(to_email: str, tenant_name: str, room_name: str,
                                ai_response: str):
    """Send AI-generated inquiry response to a potential tenant."""
    try:
        template = template_env.get_template("inquiry_response.html")
        html = template.render(
            tenant_name=tenant_name,
            room_name=room_name,
            response_body=ai_response,
            property_name=settings.PROPERTY_NAME,
            year=datetime.now().year,
        )
    except Exception:
        html = f"""
        <html><body>
        <h2>Hauula Oceanfront Retreat</h2>
        <p>Aloha {tenant_name},</p>
        <div>{ai_response.replace(chr(10), '<br>')}</div>
        <hr>
        <p><small>{settings.PROPERTY_NAME} | {settings.PROPERTY_ADDRESS}</small></p>
        </body></html>
        """

    return await send_email(
        to_email,
        f"Room Inquiry - {room_name} at {settings.PROPERTY_NAME}",
        html,
    )


async def send_booking_confirmation(to_email: str, tenant_name: str, room_name: str,
                                     check_in: str, check_out: str, pricing: dict):
    """Send booking confirmation with pricing breakdown."""
    try:
        template = template_env.get_template("booking_confirmation.html")
        html = template.render(
            tenant_name=tenant_name,
            room_name=room_name,
            check_in=check_in,
            check_out=check_out,
            pricing=pricing,
            property_name=settings.PROPERTY_NAME,
            security_deposit=settings.SECURITY_DEPOSIT,
            year=datetime.now().year,
        )
    except Exception:
        html = f"""
        <html><body>
        <h2>Booking Confirmation — {settings.PROPERTY_NAME}</h2>
        <p>Aloha {tenant_name},</p>
        <p>Your booking for <strong>{room_name}</strong> has been confirmed!</p>
        <p><strong>Check-in:</strong> {check_in}<br>
        <strong>Check-out:</strong> {check_out}</p>
        <h3>Pricing Breakdown</h3>
        <ul>
            <li>Base rent: ${pricing.get('weekly_base_rent', 600)}/week</li>
            <li>Cleaning: ${pricing.get('weekly_cleaning_fee', 100)}/week</li>
            <li>Utilities: ~${pricing.get('weekly_utility_fee', 125)}/week</li>
            <li>Common area: ${pricing.get('weekly_common_area_fee', 50)}/week</li>
            <li>Insurance: ${pricing.get('weekly_insurance_fee', 50)}/week</li>
            <li><strong>Weekly total: ${pricing.get('weekly_total', 925)}/week</strong></li>
        </ul>
        <p><strong>Security deposit (2 months): ${settings.SECURITY_DEPOSIT}</strong></p>
        <p>First half of deposit (${settings.SECURITY_DEPOSIT / 2}) due at lease signing.</p>
        <hr>
        <p><small>{settings.PROPERTY_NAME} | {settings.PROPERTY_ADDRESS}</small></p>
        </body></html>
        """

    return await send_email(
        to_email,
        f"Booking Confirmed - {room_name} at {settings.PROPERTY_NAME}",
        html,
    )


async def send_checkin_instructions(to_email: str, tenant_name: str,
                                     instructions: str):
    """Send check-in instructions before arrival."""
    try:
        template = template_env.get_template("checkin_instructions.html")
        html = template.render(
            tenant_name=tenant_name,
            instructions=instructions,
            property_name=settings.PROPERTY_NAME,
            address=settings.PROPERTY_ADDRESS,
            year=datetime.now().year,
        )
    except Exception:
        html = f"""
        <html><body>
        <h2>Check-In Instructions — {settings.PROPERTY_NAME}</h2>
        <p>Aloha {tenant_name},</p>
        <div>{instructions.replace(chr(10), '<br>')}</div>
        <hr>
        <p><small>{settings.PROPERTY_NAME} | {settings.PROPERTY_ADDRESS}</small></p>
        </body></html>
        """

    return await send_email(
        to_email,
        f"Check-In Instructions - {settings.PROPERTY_NAME}",
        html,
    )


async def send_rent_reminder(to_email: str, tenant_name: str, reminder: str):
    """Send a rent payment reminder."""
    try:
        template = template_env.get_template("rent_reminder.html")
        html = template.render(
            tenant_name=tenant_name,
            reminder_body=reminder,
            property_name=settings.PROPERTY_NAME,
            year=datetime.now().year,
        )
    except Exception:
        html = f"""
        <html><body>
        <h2>Payment Reminder — {settings.PROPERTY_NAME}</h2>
        <p>Aloha {tenant_name},</p>
        <div>{reminder.replace(chr(10), '<br>')}</div>
        <hr>
        <p><small>{settings.PROPERTY_NAME} | {settings.PROPERTY_ADDRESS}</small></p>
        </body></html>
        """

    return await send_email(
        to_email,
        f"Payment Reminder - {settings.PROPERTY_NAME}",
        html,
    )


async def send_weekly_report(report: str):
    """Send weekly report to the property owner."""
    if not settings.OWNER_EMAIL:
        logger.warning("Owner email not configured — report not sent")
        return False

    html = f"""
    <html><body>
    <h2>Weekly Property Report — {settings.PROPERTY_NAME}</h2>
    <p>Generated: {datetime.now().strftime('%B %d, %Y')}</p>
    <div>{report.replace(chr(10), '<br>')}</div>
    <hr>
    <p><small>Automated report from {settings.PROPERTY_NAME} AI Management System</small></p>
    </body></html>
    """

    return await send_email(
        settings.OWNER_EMAIL,
        f"Weekly Report - {settings.PROPERTY_NAME} - {datetime.now().strftime('%m/%d/%Y')}",
        html,
    )
