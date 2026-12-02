from uuid import uuid4
from django.conf import settings
from django.db import models

class Cart(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shopping_cart')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class CartItem(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    cart = models.ForeignKey('cart.Cart', on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey('catalog.ProductCard', on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    selected = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['cart', 'product'], name='cart_unique_product'), models.CheckConstraint(condition=models.Q(quantity__gte=1), name='cart_quantity_positive')]


class MergeReceipt(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    cart = models.ForeignKey('cart.Cart', on_delete=models.CASCADE)
    token = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

class CartMutation(models.Model):
    cart = models.ForeignKey('cart.Cart', on_delete=models.CASCADE)
    token = models.UUIDField()
    fingerprint = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['cart', 'token'], name='cart_unique_mutation')]
