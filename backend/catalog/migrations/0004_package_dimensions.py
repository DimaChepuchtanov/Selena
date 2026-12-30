from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalog", "0003_fixed_catalogs")]
    operations = [
        migrations.AddField(
            model_name="productcard",
            name="weight_g",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="productcard",
            name="length_cm",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="productcard",
            name="width_cm",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="productcard",
            name="height_cm",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
