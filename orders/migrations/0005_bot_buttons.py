from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('orders','0004_delivery')]
    operations=[migrations.AddField(model_name='botmessage',name='buttons',field=models.JSONField(default=list,blank=True))]
