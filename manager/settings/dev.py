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
