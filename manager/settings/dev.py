from __future__ import annotations

from .components import *
from .base import *

DEBUG = True

# Vite forwards API requests to the Docker service "web" (Host: web:8000).
ALLOWED_HOSTS = [
    "localhost",
    "127.0.0.1",
    "web",
]

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# Django legacy routes redirect to the React application.
import os
FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "http://localhost:5173").rstrip("/")

# Checkout is for development/acceptance until delivery and payment are integrated.
ORDER_CHECKOUT_ENABLED = True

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

# Use a separate test bot locally; webhook mode remains available explicitly.
TELEGRAM_UPDATE_MODE = os.environ.get('TELEGRAM_UPDATE_MODE', 'polling')

# Carrier integrations are disabled unless configured. Creation requires explicit opt-in.
CDEK_CLIENT_ID = os.environ.get('CDEK_CLIENT_ID', '')
CDEK_CLIENT_SECRET = os.environ.get('CDEK_CLIENT_SECRET', '')
CDEK_TEST_MODE = os.environ.get('CDEK_TEST_MODE', '1')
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
