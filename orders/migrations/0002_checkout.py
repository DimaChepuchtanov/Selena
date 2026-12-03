from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('orders', '0001_initial')]
    operations = [
        migrations.AddField(model_name='order', name='checkout_token', field=models.UUIDField(null=True, blank=True)),
        migrations.AddField(model_name='order', name='checkout_fingerprint', field=models.CharField(max_length=64, blank=True, default='')),
        migrations.AddField(model_name='order', name='stock_reserved', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='order', name='customer_comment', field=models.CharField(max_length=1000, blank=True, default='')),
        migrations.AddConstraint(model_name='order', constraint=models.UniqueConstraint(fields=['user', 'checkout_token'], name='order_unique_checkout_token')),
    ]
