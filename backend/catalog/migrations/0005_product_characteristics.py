from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalog", "0004_package_dimensions")]

    operations = [
        migrations.AddField(
            model_name="productcard",
            name="characteristics",
            field=models.JSONField(
                blank=True, default=list, verbose_name="Характеристики товара"
            ),
        ),
    ]
