# Only let the app call hosts we trust (stops the AI from calling internal addresses).
from urllib.parse import urlparse
from app import config
from app.errors import NoRetry


def check_url(url: str):
    host = urlparse(url).hostname
    allowed = config.ALLOWED_HOSTS + [urlparse(config.SELF_URL).hostname]
    if host not in allowed:
        raise NoRetry(f"host '{host}' is not in ALLOWED_HOSTS")
