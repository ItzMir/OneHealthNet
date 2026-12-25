from email.message import EmailMessage
import smtplib
import ssl

from ..core.config import get_settings


def send_account_email(to_email: str, subject: str, text_body: str, html_body: str | None = None) -> None:
    settings = get_settings()
    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
        raise RuntimeError("Email delivery is not configured. Set SMTP_HOST and SMTP_FROM_EMAIL.")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    message["To"] = to_email
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
        if settings.SMTP_USE_TLS:
            server.starttls(context=context)
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD or "")
        server.send_message(message)


def build_action_url(path: str, token: str) -> str:
    settings = get_settings()
    return f"{settings.FRONTEND_BASE_URL.rstrip('/')}{path}?token={token}"


def deliver_or_return_dev_link(to_email: str, subject: str, path: str, token: str, message: str) -> str | None:
    settings = get_settings()
    url = build_action_url(path, token)
    try:
        send_account_email(to_email, subject, f"{message}\n\n{url}\n\nIf you did not request this, ignore this email.")
        return None
    except RuntimeError:
        if not settings.is_production and settings.DEV_SHOW_AUTH_LINKS:
            return url
        raise
