import os

import httpx
from dotenv import load_dotenv
from decimal import Decimal


load_dotenv()

PAYPAL_CLIENT_ID = os.getenv("PAYPAL_CLIENT_ID")
PAYPAL_CLIENT_SECRET = os.getenv("PAYPAL_CLIENT_SECRET")
PAYPAL_BASE_URL = os.getenv(
    "PAYPAL_BASE_URL",
    "https://api-m.sandbox.paypal.com"
)

async def get_paypal_access_token():

    if not PAYPAL_CLIENT_ID or not PAYPAL_CLIENT_SECRET:
        raise ValueError("PayPal credentials are not configured")

    url = f"{PAYPAL_BASE_URL}/v1/oauth2/token"

    async with httpx.AsyncClient(timeout=30.0) as client:

        response = await client.post(
            url,
            auth=httpx.BasicAuth(
                PAYPAL_CLIENT_ID,
                PAYPAL_CLIENT_SECRET
            ),
            data={
                "grant_type": "client_credentials"
            },
            headers={
                "Accept": "application/json",
                "Accept-Language": "en_US"
            }
        )

        response.raise_for_status()

        token_data = response.json()

        return token_data["access_token"]

async def create_paypal_order(
    amount: Decimal,
    currency: str,
    transaction_number: str,
    payment_id: str
):
    access_token = await get_paypal_access_token()

    url = f"{PAYPAL_BASE_URL}/v2/checkout/orders"

    formatted_amount = format(Decimal(amount).quantize(Decimal("0.01")), ".2f")

    payload = {
        "intent": "CAPTURE",

        "payment_source": {
            "paypal": {
                "experience_context": {
                    "brand_name": "HealthInsurance",
                    "landing_page": "LOGIN",
                    "user_action": "PAY_NOW",
                    "return_url": os.getenv("PAYPAL_RETURN_URL"),
                    "cancel_url": os.getenv("PAYPAL_CANCEL_URL")
                }
            }
        },

        "purchase_units": [
            {
                "reference_id": transaction_number,
                "custom_id": payment_id,
                "description": "Health Insurance Premium Payment",
                "amount": {
                    "currency_code": currency.upper(),
                    "value": formatted_amount
                }
            }
        ]
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {access_token}"
    }

    async with httpx.AsyncClient(timeout=30.0) as client:

        response = await client.post(
            url,
            json=payload,
            headers=headers
        )

        if response.is_error:
            response.raise_for_status()
        return response.json()

async def get_paypal_order(order_id: str):
    access_token = await get_paypal_access_token()

    url = f"{PAYPAL_BASE_URL}/v2/checkout/orders/{order_id}"

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
        )

        response.raise_for_status()
        return response.json()

def get_paypal_approval_url(order: dict):

    links = order.get("links", [])

    approval_url = next(
        (
            link.get("href")
            for link in links
            if link.get("rel") in ["payer-action", "approve"]
        ),
        None
    )

    return approval_url


async def capture_paypal_order(order_id: str):
    access_token = await get_paypal_access_token()

    url = f"{PAYPAL_BASE_URL}/v2/checkout/orders/{order_id}/capture"

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
        )

        response.raise_for_status()
        return response.json()
