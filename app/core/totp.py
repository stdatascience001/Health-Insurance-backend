
import base64
import io
import hmac
import time

import pyotp
import qrcode


def generate_totp_secret() -> str:
    """Generate a unique secret for the authenticator app."""
    return pyotp.random_base32()


def generate_totp_qr_code(email: str, secret: str) -> str:
    """Generate a QR code that can be scanned by Microsoft Authenticator."""

    totp = pyotp.TOTP(secret)

    provisioning_uri = totp.provisioning_uri(
        name=email,
        issuer_name="HealthInsurance",
    )

    qr = qrcode.make(provisioning_uri)

    buffer = io.BytesIO()
    qr.save(buffer, format="PNG")

    encoded_image = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return f"data:image/png;base64,{encoded_image}"


def verify_totp_code(
    secret: str,
    code: str,
    last_counter: int | None = None,
) -> int | None:
    """Verify a six-digit authenticator code and prevent code reuse."""

    if not secret or not code or not code.isdigit() or len(code) != 6:
        return None

    totp = pyotp.TOTP(secret)

    current_counter = int(time.time() // totp.interval)

    for counter in (
        current_counter,
        current_counter - 1,
        current_counter + 1,
    ):
        if last_counter is not None and counter <= last_counter:
            continue

        generated_code = totp.generate_otp(counter)

        if hmac.compare_digest(generated_code, code):
            return counter

    return None
