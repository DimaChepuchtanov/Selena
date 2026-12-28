from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('cart', '0001_initial')]
    operations = [
        migrations.AddField(model_name='cartitem', name='selected',
                            field=models.BooleanField(default=True)),
        migrations.CreateModel(
            name='CartMutation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('token', models.UUIDField()),
                ('fingerprint', models.CharField(max_length=200)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('cart', models.ForeignKey(on_delete=models.CASCADE, to='cart.cart')),
            ],
            options={'constraints': [models.UniqueConstraint(fields=['cart', 'token'], name='cart_unique_mutation')]},
        ),
    ]
