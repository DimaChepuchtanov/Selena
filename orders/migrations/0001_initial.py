from uuid import uuid4
from django.conf import settings
from django.db import models
from django.db import migrations


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ('catalog', '0002_insert_catalog_data')]
    operations = [
        migrations.CreateModel(name='Order', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('number', models.CharField(max_length=40, unique=True)),
            ('user', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')),
            ('status', models.CharField(max_length=24, choices=[('pending','Ожидает оплаты'),('accepted','Принят'),('assembling','Собирается'),('shipped','Передан в доставку'),('delivered','Получен'),('cancelled','Отменён')], default='pending')),
            ('total', models.PositiveBigIntegerField(default=0)),
            ('delivery_snapshot', models.JSONField(default=dict)),
            ('tracking_number', models.CharField(max_length=100, blank=True, default='')),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('updated_at', models.DateTimeField(auto_now=True)),
        ]),
        migrations.CreateModel(name='OrderItem', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('order', models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='items')),
            ('product', models.ForeignKey('catalog.ProductCard', on_delete=models.SET_NULL, null=True, blank=True)),
            ('product_name', models.CharField(max_length=200)),
            ('unit_price', models.PositiveIntegerField()),
            ('quantity', models.PositiveIntegerField()),
        ], options={'constraints': [models.CheckConstraint(condition=models.Q(quantity__gte=1), name='order_item_quantity_positive')]}),
        migrations.CreateModel(name='OrderStatusHistory', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('order', models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='history')),
            ('status', models.CharField(max_length=24)),
            ('changed_at', models.DateTimeField(auto_now_add=True)),
            ('changed_by', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)),
        ]),
    ]
