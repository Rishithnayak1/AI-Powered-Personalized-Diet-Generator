import os
import ssl
import smtplib
import logging

from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from dotenv import load_dotenv
from email.message import EmailMessage
from email.utils import formataddr
from database import get_db


load_dotenv(
    Path(__file__).resolve().parent / ".env"
)

logger = logging.getLogger("uvicorn.error")


def send_email(
    recipient: str,
    subject: str,
    body: str
):

    recipient = recipient.strip()

    sender = os.getenv("EMAIL_SENDER", "")

    app_password = "".join(
        os.getenv("EMAIL_APP_PASSWORD", "").split()
    )

    allowed_recipients = {
        email.strip().lower()
        for email in os.getenv(
            "EMAIL_ALLOWED_RECIPIENTS", ""
        ).split(",")
        if email.strip()
    }

    if not sender or not app_password:
        raise RuntimeError(
            "Email credentials are not configured."
        )

    # Allow approved test recipients or registered users.

    if recipient.lower() not in allowed_recipients:

        notify_registered_users = os.getenv(
            "EMAIL_NOTIFY_REGISTERED_USERS",
            "false"
        ).lower() == "true"

        if not notify_registered_users:
            raise RuntimeError(
                "Recipient is not approved for email testing."
            )

        with get_db() as conn:

            registered_user = conn.execute("""
                SELECT id
                FROM users
                WHERE email = ?
            """, (recipient.lower(),)).fetchone()

        if registered_user is None:
            raise RuntimeError(
                "Recipient is not a registered user."
            )

    # Construct email message.

    message = EmailMessage()

    message["From"] = formataddr(
        ("POSHIKA", sender)
    )

    message["To"] = recipient
    message["Subject"] = subject

    message.set_content(body)

    context = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        context=context,
        timeout=15
    ) as smtp:

        smtp.login(sender, app_password)
        smtp.send_message(message)


def send_notification(
    recipient: str,
    subject: str,
    body: str
):

    try:

        send_email(recipient, subject, body)

        logger.info(
            "POSHIKA email notification sent."
        )

    except Exception as error:

        logger.warning(
            "Email notification failed: %s",
            type(error).__name__
        )


def send_registration_email(
    recipient: str,
    full_name: str
):

    subject = "Welcome to POSHIKA!"

    body = f"""Hello {full_name},

Welcome to POSHIKA, your personalized nutrition companion.

Your account has been created successfully.

You can now log in, complete your nutrition profile,
and explore the available features.

Thank you for joining POSHIKA!

Regards,
Team POSHIKA
"""

    send_notification(
        recipient,
        subject,
        body
    )


def send_login_email(
    recipient: str,
    full_name: str
):

    login_time = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%d %B %Y, %I:%M %p IST")

    subject = "POSHIKA - Successful Login Alert"

    body = f"""Hello {full_name},

A successful login to your POSHIKA account was detected.

Account: {recipient}
Date and time: {login_time}
Status: Successful login

If this was not you, please secure your account.

Regards,
Team POSHIKA
"""

    send_notification(
        recipient,
        subject,
        body
    )
def send_verification_email(
    recipient: str,
    full_name: str,
    code: str
):

    subject = "POSHIKA - Email Verification"

    body = f"""Hello {full_name},

Your POSHIKA email verification code is:

{code}

This code is valid for 10 minutes.

Do not share this code with anyone.

If you did not request verification, please ignore
this email.

Regards,
Team POSHIKA
"""

    send_notification(
        recipient,
        subject,
        body
    )
def send_password_reset_email(
    recipient: str,
    full_name: str,
    code: str
):

    subject = "POSHIKA - Password Reset"

    body = f"""Hello {full_name},

We received a request to reset your POSHIKA password.

Your password recovery code is:

{code}

This code is valid for 10 minutes.

Do not share this code with anyone.

If you did not request a password reset,
please ignore this email.

Regards,
Team POSHIKA
"""

    send_notification(
        recipient,
        subject,
        body
    )


def send_password_changed_email(
    recipient: str,
    full_name: str
):

    subject = "POSHIKA - Password Changed"

    body = f"""Hello {full_name},

Your POSHIKA password has been changed successfully.

For your security, previous login sessions
have been terminated.

Please log in using your new password.

If you did not make this change, please
secure your email account.

Regards,
Team POSHIKA
"""

    send_notification(
        recipient,
        subject,
        body
    )