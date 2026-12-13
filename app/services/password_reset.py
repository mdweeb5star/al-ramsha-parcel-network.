import json
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.core.config import Settings


def send_password_reset_email(settings: Settings, recipient: str, token: str) -> None:
    if not settings.password_reset_email_configured:
        raise RuntimeError("password_reset_email_not_configured")

    assert settings.brevo_api_key is not None
    assert settings.password_reset_base_url is not None
    reset_url = (
        settings.password_reset_base_url.rstrip("/")
        + "/#password-reset="
        + quote(token, safe="")
    )
    body = (
        "Hello,\n\n"
        "We received a request to reset the password for your Al-Ramsha account.\n"
        "Use the one-time link below within the next "
        f"{settings.password_reset_ttl_minutes} minutes:\n\n"
        f"{reset_url}\n\n"
        "If you did not request this change, ignore this email. Your password will not change.\n"
        "\n---\n\n"
        "مرحباً،\n\n"
        "تلقينا طلباً لإعادة تعيين كلمة المرور لحسابك في شبكة الرمش.\n"
        "استخدم الرابط لمرة واحدة خلال "
        f"{settings.password_reset_ttl_minutes} دقيقة:\n\n"
        f"{reset_url}\n\n"
        "إذا لم تطلب هذا التغيير، فتجاهل الرسالة. لن تتغير كلمة مرورك.\n"
    )
    payload = {
        "sender": {
            "name": settings.password_reset_from_name,
            "email": settings.password_reset_from_email,
        },
        "to": [{"email": recipient}],
        "subject": "Al-Ramsha password reset",
        "textContent": body,
    }
    request = Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": settings.brevo_api_key.get_secret_value(),
            "content-type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError("password_reset_email_delivery_failed")


def send_customer_verification_email(settings: Settings, recipient: str, token: str) -> None:
    if not settings.password_reset_email_configured:
        raise RuntimeError("customer_verification_email_not_configured")

    assert settings.brevo_api_key is not None
    assert settings.password_reset_base_url is not None
    verify_url = (
        settings.password_reset_base_url.rstrip("/")
        + "/#customer-verify="
        + quote(token, safe="")
    )
    body = (
        "Hello,\n\n"
        "A request was made to create an Al-Ramsha customer account using this email.\n"
        "Verify the email and finish creating your account with this one-time link:\n\n"
        f"{verify_url}\n\n"
        "If you did not request this, ignore the message. No account was created.\n"
        "\n---\n\n"
        "مرحباً،\n\n"
        "تم طلب إنشاء حساب عميل في شبكة الرمش باستخدام هذا البريد الإلكتروني.\n"
        "أكد بريدك الإلكتروني وأكمل إنشاء الحساب عبر الرابط لمرة واحدة:\n\n"
        f"{verify_url}\n\n"
        "إذا لم تطلب ذلك، فتجاهل الرسالة. لم يتم إنشاء حساب.\n"
    )
    payload = {
        "sender": {
            "name": settings.password_reset_from_name,
            "email": settings.password_reset_from_email,
        },
        "to": [{"email": recipient}],
        "subject": "Verify your Al-Ramsha customer account",
        "textContent": body,
    }
    request = Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": settings.brevo_api_key.get_secret_value(),
            "content-type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError("customer_verification_email_delivery_failed")


def send_password_reset_sms(settings: Settings, recipient: str, token: str) -> None:
    if not settings.password_reset_sms_configured:
        raise RuntimeError("password_reset_sms_not_configured")

    assert settings.brevo_sms_api_key is not None
    assert settings.brevo_sms_sender is not None
    assert settings.password_reset_base_url is not None
    reset_url = (
        settings.password_reset_base_url.rstrip("/")
        + "/#password-reset="
        + quote(token, safe="")
    )
    content = f"Al-Ramsha reset: {reset_url}"
    payload = {
        "sender": settings.brevo_sms_sender,
        "recipient": recipient,
        "content": content,
        "type": "transactional",
    }
    request = Request(
        "https://api.brevo.com/v3/transactionalSMS/send",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": settings.brevo_sms_api_key.get_secret_value(),
            "content-type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError("password_reset_sms_delivery_failed")
