from uuid import uuid4
from django.conf import settings
from django.db import models
from django.db import migrations


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='DeliveryAddress', fields=[
            ('uuid', models.UUIDField(primary_key=True, default=uuid4, editable=False, serialize=False)),
            ('user', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='delivery_addresses')),
            ('service', models.CharField(max_length=20, choices=[('cdek','СДЭК'),('russian_post','Почта России')])),
            ('data', models.JSONField(default=dict)),
            ('updated_at', models.DateTimeField(auto_now=True)),
        ], options={'constraints': [models.UniqueConstraint(fields=['user','service'], name='delivery_unique_service')]}),
    ]
