from __future__ import annotations

from uuid import uuid4

from django.conf import settings
from django.db.models import (
    Q,
    Model,
    CharField,
    DateTimeField,
    ForeignKey,
    OneToOneField,
    PositiveIntegerField,
    BooleanField,
    UniqueConstraint,
    CheckConstraint,
    CASCADE,
    UUIDField
)


class Cart(Model):
    uuid = UUIDField(primary_key=True, default=uuid4, editable=False)
    user = OneToOneField(settings.AUTH_USER_MODEL, on_delete=CASCADE, related_name='shopping_cart')
    created_at = DateTimeField(auto_now_add=True)
    updated_at = DateTimeField(auto_now=True)


class CartItem(Model):
    uuid = UUIDField(primary_key=True, default=uuid4, editable=False)
    cart = ForeignKey(Cart, on_delete=CASCADE, related_name='items')
    product = ForeignKey('catalog.ProductCard', on_delete=CASCADE)
    quantity = PositiveIntegerField()
    selected = BooleanField(default=True)

    class Meta:
        constraints = [
            UniqueConstraint(
                fields=['cart', 'product'],
                name='cart_unique_product'
            ), 
            CheckConstraint(
                condition=Q(quantity__gte=1), 
                name='cart_quantity_positive'
            )
        ]


class MergeReceipt(Model):
    uuid = UUIDField(primary_key=True, default=uuid4, editable=False)
    cart = ForeignKey(Cart, on_delete=CASCADE)
    token = UUIDField(unique=True)
    created_at = DateTimeField(auto_now_add=True)


class CartMutation(Model):
    cart = ForeignKey('cart.Cart', on_delete=CASCADE)
    token = UUIDField()
    fingerprint = CharField(max_length=200)
    created_at = DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [UniqueConstraint(fields=['cart', 'token'], name='cart_unique_mutation')]
