import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from orders.api import expire_due
from delivery.shipping import refresh_due
from orders.models import LinkChallenge
from django.utils import timezone
from django.conf import settings
from notifications.service import dispatch_one, discard_disabled_messages, configured, TelegramPoller, telegram_call, safe_error, register_telegram_commands


class Command(BaseCommand):
    help = 'Deliver durable bot notifications and expire unpaid reservations.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        poller = TelegramPoller()
        self.stdout.write('Bot worker started; Telegram mode: ' + settings.TELEGRAM_UPDATE_MODE)
        discard_disabled_messages()
        if configured('telegram'):
            try:
                me = telegram_call('getMe')
                if me.get('username','').lower() != settings.TELEGRAM_BOT_USERNAME.strip().lstrip('@').lower():
                    self.stderr.write('Telegram username does not match token. Check TELEGRAM_BOT_USERNAME.')
                else:
                    self.stdout.write('Telegram token accepted.')
                    try:
                        register_telegram_commands()
                        self.stdout.write('Telegram commands registered.')
                    except Exception as exc:
                        self.stderr.write('Telegram command registration failed: '+safe_error(exc))
                info = telegram_call('getWebhookInfo')
                if settings.TELEGRAM_UPDATE_MODE == 'polling' and info.get('url'):
                    self.stderr.write('Telegram polling blocked: webhook registered. Use a separate test bot or explicitly remove its webhook.')
                elif settings.TELEGRAM_UPDATE_MODE == 'webhook' and not info.get('url'):
                    self.stderr.write('Telegram webhook is not registered.')
                elif settings.TELEGRAM_UPDATE_MODE=='webhook' and info.get('allowed_updates') and 'callback_query' not in info['allowed_updates']:
                    self.stderr.write('Telegram webhook must include callback_query. Re-register using existing URL and secret.')
            except Exception as exc:
                self.stderr.write('Telegram diagnostics: ' + safe_error(exc))
        else:
            self.stdout.write('Telegram disabled.' if not settings.TELEGRAM_ENABLED else 'Telegram not configured.')
        while True:
            close_old_connections()
            expire_due()
            try:
                count = poller.poll()
                if count:
                    self.stdout.write(f'Telegram updates processed: {count}')
            except Exception as exc:
                self.stderr.write('Telegram polling failed: ' + safe_error(exc))
            LinkChallenge.objects.filter(expires_at__lte=timezone.now()).delete()
            for _ in range(5):
                if not dispatch_one():
                    break
            refresh_due()
            if options['once']:
                return
            time.sleep(2 if settings.TELEGRAM_UPDATE_MODE == 'polling' and configured('telegram') else 5)
