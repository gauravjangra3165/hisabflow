import logging
import smtplib
from email.message import EmailMessage

from app.core.config import Settings

logger = logging.getLogger(__name__)


def send_password_reset_email(
    settings: Settings,
    *,
    to_email: str,
    full_name: str,
    reset_token: str,
) -> bool:
    """Send password reset link via SMTP if configured. Returns False if SMTP is not set up."""
    if not settings.smtp_configured or not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
        logger.info("SMTP not configured; password reset email was not dispatched.")
        return False

    reset_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password?token={reset_token}"

    message = EmailMessage()
    message["Subject"] = "Reset your HisabFlow password"
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = to_email
    message.set_content(
        f"Hi {full_name},\n\n"
        f"We received a request to reset your HisabFlow password.\n"
        f"Use this link within {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes:\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email."
    )

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(message)
        logger.info("Password reset email dispatched successfully.")
        return True
    except (OSError, smtplib.SMTPException) as exc:
        logger.error("Failed to dispatch password reset email: %s", type(exc).__name__)
        return False
