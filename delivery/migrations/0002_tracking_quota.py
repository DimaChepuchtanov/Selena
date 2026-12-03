from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('delivery','0001_initial')]
    operations = [
        migrations.CreateModel(name='TrackingQuota',fields=[
            ('provider',models.CharField(max_length=20,primary_key=True,serialize=False)),
            ('attempts',models.JSONField(default=list)),
        ]),
    ]
