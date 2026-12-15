from google.oauth2 import id_token
from google.auth.transport import requests

from app.core.config import settings


def verify_google_token(token: str):
    try:
        id_info = id_token.verify_oauth2_token(
            token,
            requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )
        return id_info
    except ValueError:
        return None
    