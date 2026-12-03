from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('orders','0003_manual_orders_and_messengers'), ('catalog','0004_package_dimensions')]
    operations = [
        migrations.AddField(model_name='order',name='shipment',field=models.JSONField(default=dict,blank=True)),
        migrations.AddField(model_name='order',name='tracking_due',field=models.DateTimeField(null=True,blank=True,db_index=True)),
        migrations.AddField(model_name='orderitem',name='package_snapshot',field=models.JSONField(default=dict,blank=True)),
    ]
