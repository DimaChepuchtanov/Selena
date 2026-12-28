"""Seed synthetic integration records in the isolated browser-test database."""
import os
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from catalog.models import ProductCatalog, ProductCard
from backend.orders.models import Order, OrderItem, MessengerLink

class Command(BaseCommand):
    help = 'Create synthetic profile browser-test data (CI development stack only).'

    def handle(self, *args, **options):
        if not settings.DEBUG or os.environ.get('SELENA_PROFILE_TEST') != '1':
            raise CommandError('Browser test fixtures require the isolated development stack.')
        password = os.environ.get('SELENA_PROFILE_TEST_PASSWORD')
        if not password:
            raise CommandError('Missing ephemeral test password.')
        user_model = get_user_model()
        buyer = user_model.objects.create_user(login='profile-browser@example.com', password=password)
        other = user_model.objects.create_user(login='profile-other@example.com', password=password)
        # Isolated UI test only; no real messages are sent. Live linking is tested separately.
        MessengerLink.objects.create(user=other, provider='telegram', external_id='synthetic-browser')
        catalog = ProductCatalog.objects.get(code='cards')
        product = ProductCard.objects.create(name='Profile browser deck', describe='Test deck', price=1000,
                                             stock=5, catalog=catalog, is_published=True)
        order = Order.objects.create(number='BROWSER-PROFILE-001', user=buyer, status='accepted', total=2000,
                                     delivery_snapshot={'fio': 'Original recipient', 'city': 'Perm'})
        OrderItem.objects.create(order=order, product=product, product_name=product.name, unit_price=1000, quantity=2)
        Order.objects.create(number='BROWSER-PROFILE-002', user=buyer, status='delivered', total=1000)
        self.stdout.write(str(product.pk))
