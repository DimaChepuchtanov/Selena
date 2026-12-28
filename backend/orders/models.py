from uuid import uuid4
from django.conf import settings
from django.db import models

class Order(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    number = models.CharField(max_length=40, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    status = models.CharField(max_length=24, choices=[('pending','Новая заявка'),('negotiating','На согласовании'),('accepted','Подтверждён'),('assembling','Собирается'),('shipped','Передан в доставку'),('delivered','Получен'),('cancelled','Отменён')], default='pending')
    total = models.PositiveBigIntegerField(default=0)
    checkout_token = models.UUIDField(null=True, blank=True)
    checkout_fingerprint = models.CharField(max_length=64, blank=True, default='')
    stock_reserved = models.BooleanField(default=False)
    reserve_until = models.DateTimeField(null=True, blank=True, db_index=True)
    payment_status = models.CharField(max_length=24, default='legacy')
    shipping_cost = models.PositiveIntegerField(null=True, blank=True)
    payment_details = models.TextField(blank=True, default='')
    customer_comment = models.CharField(max_length=1000, blank=True, default='')
    delivery_snapshot = models.JSONField(default=dict)
    shipment = models.JSONField(default=dict, blank=True)
    tracking_due = models.DateTimeField(null=True, blank=True, db_index=True)
    tracking_number = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'checkout_token'], name='order_unique_checkout_token')]


class OrderItem(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    order = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey('catalog.ProductCard', on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=200)
    unit_price = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField()
    package_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gte=1), name='order_item_quantity_positive')]


class OrderStatusHistory(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    order = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='history')
    status = models.CharField(max_length=24)
    changed_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

class MessengerLink(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    provider = models.CharField(max_length=16)
    external_id = models.CharField(max_length=32)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['provider', 'external_id'], condition=models.Q(active=True), name='unique_active_messenger_identity'),
            models.UniqueConstraint(fields=['user', 'provider'], condition=models.Q(active=True), name='unique_active_user_messenger'),
        ]


class LinkChallenge(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    provider = models.CharField(max_length=16)
    token_hash = models.CharField(max_length=64, unique=True)
    code_hash = models.CharField(max_length=64, blank=True, default='')
    external_id = models.CharField(max_length=32, blank=True, default='')
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)


class BotMessage(models.Model):
    link = models.ForeignKey(MessengerLink, null=True, blank=True, on_delete=models.SET_NULL)
    provider = models.CharField(max_length=16)
    external_id = models.CharField(max_length=32)
    text = models.TextField()
    direction = models.CharField(max_length=12, default='out')
    state = models.CharField(max_length=12, default='queued', db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    dedupe = models.CharField(max_length=200, null=True, blank=True, unique=True)
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.SET_NULL)
    secret = models.BooleanField(default=False)
    buttons = models.JSONField(default=list, blank=True)


class BotEvent(models.Model):
    provider = models.CharField(max_length=16)
    event_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['provider', 'event_id'], name='unique_bot_event')]


class SellerPayment(models.Model):
    details = models.TextField(blank=True, default='')
