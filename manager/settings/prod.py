"""Production settings. Activate with DJANGO_SETTINGS_MODULE=manager.settings.prod.

The shared hosting and VPS deployments use the same Django security defaults;
the proxy trust setting is *never* enabled unless the operator opts in.
"""
import os
import re
from pathlib import Path

from .components import *  # noqa: F401,F403
from .base import *  # noqa: F401,F403

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEBUG = False

SITE_DOMAIN = os.environ.get("SITE_DOMAIN", "").strip().lower()
if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?", SITE_DOMAIN):
    raise RuntimeError("SITE_DOMAIN must be a hostname, e.g. example.ru")
if ".." in SITE_DOMAIN or "." not in SITE_DOMAIN:
    raise RuntimeError("SITE_DOMAIN must be a valid domain, e.g. example.ru")
if not SECRET_KEY or len(SECRET_KEY) < 32 or SECRET_KEY.startswith("REPLACE_"):
    raise RuntimeError("Set a unique SECRET_KEY of at least 32 characters")

ALLOWED_HOSTS = [SITE_DOMAIN, f"www.{SITE_DOMAIN}"]
FRONTEND_ORIGIN = f"https://{SITE_DOMAIN}"
CSRF_TRUSTED_ORIGINS = [FRONTEND_ORIGIN, f"https://www.{SITE_DOMAIN}"]

# /static/ belongs to the compiled React SPA, not Django's collected assets.
STATIC_URL = "/django-static/"
STATIC_ROOT = PROJECT_ROOT / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = PROJECT_ROOT / "media"

USE_HTTPS = os.environ.get("USE_HTTPS", "1") == "1"
SECURE_SSL_REDIRECT = USE_HTTPS
SESSION_COOKIE_SECURE = USE_HTTPS
CSRF_COOKIE_SECURE = USE_HTTPS
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # the frontend reads the CSRF token via /user/csrf/
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

# Enable only behind a trusted proxy that overwrites any supplied X-Forwarded-Proto.
if os.environ.get("TRUST_PROXY_SSL_HEADER", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# HSTS must be explicitly activated after TLS is verified for the real domain.
SECURE_HSTS_SECONDS = int(os.environ.get("HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = False

# Database is PostgreSQL; remote PostgreSQL connections must use TLS.
DATABASES["default"]["CONN_MAX_AGE"] = 60
db_host = str(DATABASES["default"]["HOST"]).strip().lower()
# The Docker service "db" uses a private, internal network.
internal_docker_db = db_host == "db" and os.environ.get("SELENA_INTERNAL_DB") == "1"
remote_db = (
    db_host not in {"localhost", "127.0.0.1", "::1", "/var/run/postgresql"}
    and not internal_docker_db
)
sslmode = os.environ.get("PG_SSLMODE", "require" if remote_db else "prefer")
if remote_db and sslmode not in {"require", "verify-ca", "verify-full"}:
    raise RuntimeError("Remote PostgreSQL requires PG_SSLMODE=require, verify-ca or verify-full")
DATABASES["default"]["OPTIONS"] = {"sslmode": sslmode}

# Explicit activation after bot and manual payment acceptance.
ORDER_CHECKOUT_ENABLED = os.environ.get('ORDER_CHECKOUT_ENABLED', '0') == '1'

# Bot credentials are never included in frontend bundles.
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_BOT_USERNAME = os.environ.get('TELEGRAM_BOT_USERNAME', '')
TELEGRAM_WEBHOOK_SECRET = os.environ.get('TELEGRAM_WEBHOOK_SECRET', '')
VK_BOT_TOKEN = os.environ.get('VK_BOT_TOKEN', '')
VK_GROUP_ID = os.environ.get('VK_GROUP_ID', '')
VK_CALLBACK_SECRET = os.environ.get('VK_CALLBACK_SECRET', '')
VK_CALLBACK_CONFIRMATION = os.environ.get('VK_CALLBACK_CONFIRMATION', '')

TELEGRAM_ADMIN_ID = os.environ.get('TELEGRAM_ADMIN_ID', '')
VK_ADMIN_ID = os.environ.get('VK_ADMIN_ID', '')

TELEGRAM_UPDATE_MODE = 'webhook'

# Carrier integrations are disabled unless configured. Creation requires explicit opt-in.
CDEK_CLIENT_ID = os.environ.get('CDEK_CLIENT_ID', '')
CDEK_CLIENT_SECRET = os.environ.get('CDEK_CLIENT_SECRET', '')
CDEK_TEST_MODE = os.environ.get('CDEK_TEST_MODE', '0')
CDEK_ORIGIN_CITY_CODE = os.environ.get('CDEK_ORIGIN_CITY_CODE', '')
CDEK_ORIGIN_POINT = os.environ.get('CDEK_ORIGIN_POINT', '')
CDEK_TARIFF_POINT = os.environ.get('CDEK_TARIFF_POINT', '136')
CDEK_TARIFF_COURIER = os.environ.get('CDEK_TARIFF_COURIER', '137')
POST_TOKEN = os.environ.get('POST_TOKEN', '')
POST_USER_KEY = os.environ.get('POST_USER_KEY', '')
POST_ORIGIN_INDEX = os.environ.get('POST_ORIGIN_INDEX', '')
POST_MAIL_TYPE = os.environ.get('POST_MAIL_TYPE', 'POSTAL_PARCEL')
POST_MAIL_CATEGORY = os.environ.get('POST_MAIL_CATEGORY', 'ORDINARY')
POST_TRACKING_LOGIN = os.environ.get('POST_TRACKING_LOGIN', '')
POST_TRACKING_PASSWORD = os.environ.get('POST_TRACKING_PASSWORD', '')
DELIVERY_CREATE_ENABLED = os.environ.get('DELIVERY_CREATE_ENABLED', '0')
DELIVERY_TRACKING_ENABLED = os.environ.get('DELIVERY_TRACKING_ENABLED', '1')

# No-contract tracking via the documented 17TRACK API. Only tracking numbers are sent.
TRACK17_API_KEY = os.environ.get('TRACK17_API_KEY', '')
TRACK17_CDEK_CODE = os.environ.get('TRACK17_CDEK_CODE', '')
TRACK17_POST_CODE = os.environ.get('TRACK17_POST_CODE', '')
