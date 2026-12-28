from uuid import uuid4
from django.conf import settings
from django.db import models
from django.db import migrations


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ('catalog', '0002_insert_catalog_data')]
    operations = [
        migrations.CreateModel(name='Cart', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('user', models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shopping_cart')),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('updated_at', models.DateTimeField(auto_now=True)),
        ]),
        migrations.CreateModel(name='CartItem', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('cart', models.ForeignKey('cart.Cart', on_delete=models.CASCADE, related_name='items')),
            ('product', models.ForeignKey('catalog.ProductCard', on_delete=models.CASCADE)),
            ('quantity', models.PositiveIntegerField()),
        ], options={'constraints': [models.UniqueConstraint(fields=['cart', 'product'], name='cart_unique_product'), models.CheckConstraint(condition=models.Q(quantity__gte=1), name='cart_quantity_positive')]}),
        migrations.CreateModel(name='MergeReceipt', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('cart', models.ForeignKey('cart.Cart', on_delete=models.CASCADE)),
            ('token', models.UUIDField(unique=True)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ]),
    ]
