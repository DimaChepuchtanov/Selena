import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from orders.api import expire_due
from orders.models import LinkChallenge
from django.utils import timezone
from notifications.service import dispatch_one


class Command(BaseCommand):
    help = 'Deliver durable bot notifications and expire unpaid reservations.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            expire_due()
            LinkChallenge.objects.filter(expires_at__lte=timezone.now()).delete()
            for _ in range(20):
                if not dispatch_one():
                    break
            if options['once']:
                return
            time.sleep(5)
