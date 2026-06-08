"""Email delivery abstraction (SMTP / SendGrid / Console)."""

from __future__ import annotations

from email.message import EmailMessage

import aiosmtplib
from jinja2 import Environment, select_autoescape

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

_jinja = Environment(autoescape=select_autoescape(["html", "xml"]))

ALERT_HTML_TEMPLATE = _jinja.from_string(
    """
    <html>
    <body style="font-family: Arial, sans-serif; color: #222; max-width: 600px; margin: auto;">
        <h2 style="color: #c8102e;">Price Alert Triggered</h2>
        <p>Your tracked product has hit a price within your target range.</p>
        <table style="border-collapse: collapse; width: 100%; margin: 16px 0;">
            <tr><td style="padding: 4px 8px;"><strong>Product</strong></td><td>{{ product_name }}</td></tr>
            <tr><td style="padding: 4px 8px;"><strong>SKU</strong></td><td>{{ sku }}</td></tr>
            <tr><td style="padding: 4px 8px;"><strong>Store</strong></td><td>{{ store_name }}{% if store_city %}, {{ store_city }}{% endif %}</td></tr>
            <tr><td style="padding: 4px 8px;"><strong>Current price</strong></td><td><span style="color: #1f9d55;">${{ price }}</span></td></tr>
            <tr><td style="padding: 4px 8px;"><strong>Your range</strong></td><td>${{ min_price }} – ${{ max_price }}</td></tr>
        </table>
        {% if product_url %}
            <p><a href="{{ product_url }}" style="background:#c8102e;color:white;padding:10px 16px;text-decoration:none;border-radius:4px;">View on Canadian Tire</a></p>
        {% endif %}
        <p style="color: #888; font-size: 12px; margin-top: 24px;">You can manage or disable this alert in your Canadian Tire Scraper dashboard.</p>
    </body>
    </html>
    """
)


async def send_alert_email(
    to_email: str,
    subject: str,
    *,
    product_name: str,
    sku: str,
    store_name: str,
    store_city: str | None,
    price: str,
    min_price: str,
    max_price: str,
    product_url: str | None,
) -> None:
    body = ALERT_HTML_TEMPLATE.render(
        product_name=product_name,
        sku=sku,
        store_name=store_name,
        store_city=store_city,
        price=price,
        min_price=min_price,
        max_price=max_price,
        product_url=product_url,
    )

    if settings.email_provider == "sendgrid":
        await _send_via_sendgrid(to_email, subject, body)
    elif settings.email_provider == "smtp":
        await _send_via_smtp(to_email, subject, body)
    else:
        log.info(
            "email_console",
            to=to_email,
            subject=subject,
            product=product_name,
            store=store_name,
            price=price,
        )


async def _send_via_smtp(to_email: str, subject: str, html_body: str) -> None:
    msg = EmailMessage()
    msg["From"] = f"{settings.email_from_name} <{settings.email_from}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content("Your tracked product has hit a price within your target range.")
    msg.add_alternative(html_body, subtype="html")

    await aiosmtplib.send(
        msg,
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=settings.smtp_password,
        start_tls=True,
    )


async def _send_via_sendgrid(to_email: str, subject: str, html_body: str) -> None:
    # sendgrid is sync; run in a thread to avoid blocking the loop.
    import asyncio

    def _send() -> None:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import Mail

        message = Mail(
            from_email=(settings.email_from, settings.email_from_name),
            to_emails=to_email,
            subject=subject,
            html_content=html_body,
        )
        client = SendGridAPIClient(settings.smtp_password)
        client.send(message)

    await asyncio.to_thread(_send)
