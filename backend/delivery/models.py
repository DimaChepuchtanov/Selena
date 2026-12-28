from uuid import uuid4
from django.conf import settings
from django.db import models

class DeliveryAddress(models.Model):
    uuid = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='delivery_addresses')
    service = models.CharField(max_length=20, choices=[('cdek','СДЭК'),('russian_post','Почта России')])
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','service'], name='delivery_unique_service')]


class TrackingQuota(models.Model):
    provider = models.CharField(max_length=20, primary_key=True)
    attempts = models.JSONField(default=list)
