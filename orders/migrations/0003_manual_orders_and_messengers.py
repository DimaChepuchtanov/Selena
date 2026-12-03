from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('orders', '0002_checkout'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AlterField(model_name='order', name='status', field=models.CharField(max_length=24, choices=[('pending','Новая заявка'),('negotiating','На согласовании'),('accepted','Подтверждён'),('assembling','Собирается'),('shipped','Передан в доставку'),('delivered','Получен'),('cancelled','Отменён')], default='pending')),
        migrations.AddField(model_name='order', name='reserve_until', field=models.DateTimeField(null=True, blank=True, db_index=True)),
        migrations.AddField(model_name='order', name='payment_status', field=models.CharField(max_length=24, default='legacy')),
        migrations.AddField(model_name='order', name='shipping_cost', field=models.PositiveIntegerField(null=True, blank=True)),
        migrations.AddField(model_name='order', name='payment_details', field=models.TextField(blank=True, default='')),
        migrations.CreateModel(name='MessengerLink', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('provider', models.CharField(max_length=16)), ('external_id', models.CharField(max_length=32)),
            ('active', models.BooleanField(default=True)), ('created_at', models.DateTimeField(auto_now_add=True)),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
        ], options={'constraints': [
            models.UniqueConstraint(fields=['provider','external_id'], condition=models.Q(active=True), name='unique_active_messenger_identity'),
            models.UniqueConstraint(fields=['user','provider'], condition=models.Q(active=True), name='unique_active_user_messenger'),
        ]}),
        migrations.CreateModel(name='LinkChallenge', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('provider', models.CharField(max_length=16)), ('token_hash', models.CharField(max_length=64, unique=True)),
            ('code_hash', models.CharField(max_length=64, blank=True, default='')), ('external_id', models.CharField(max_length=32, blank=True, default='')),
            ('expires_at', models.DateTimeField()), ('attempts', models.PositiveSmallIntegerField(default=0)),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name='BotMessage', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('provider', models.CharField(max_length=16)), ('external_id', models.CharField(max_length=32)),
            ('text', models.TextField()), ('direction', models.CharField(max_length=12, default='out')),
            ('state', models.CharField(max_length=12, default='queued', db_index=True)),
            ('attempts', models.PositiveIntegerField(default=0)), ('next_attempt', models.DateTimeField(db_index=True)),
            ('created_at', models.DateTimeField(auto_now_add=True)), ('dedupe', models.CharField(max_length=200, null=True, blank=True, unique=True)),
            ('secret', models.BooleanField(default=False)),
            ('link', models.ForeignKey(null=True, blank=True, on_delete=django.db.models.deletion.SET_NULL, to='orders.messengerlink')),
            ('order', models.ForeignKey(null=True, blank=True, on_delete=django.db.models.deletion.SET_NULL, to='orders.order')),
        ]),
        migrations.CreateModel(name='BotEvent', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('provider', models.CharField(max_length=16)), ('event_id', models.CharField(max_length=100)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ], options={'constraints': [models.UniqueConstraint(fields=['provider','event_id'], name='unique_bot_event')]}),
        migrations.CreateModel(name='SellerPayment', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('details', models.TextField(blank=True, default='')),
        ]),
    ]
