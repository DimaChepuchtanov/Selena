import uuid

from django.db import migrations, models


def insert_roles(apps, schema_editor):
    """Создаёт исходные роли для совместимости со следующими миграциями."""
    roles = apps.get_model("identity", "Role").objects.using(
        schema_editor.connection.alias
    )
    for name in ("Пользователь", "Администратор"):
        roles.get_or_create(role=name)


class Migration(migrations.Migration):
    # Dependencies on AUTH_USER_MODEL resolve to this app's first migration.
    initial = True
    replaces = [
        ("identity", "0001_create_role_model"),
        ("identity", "0002_create_role_data"),
        ("identity", "0003_create_user_model"),
    ]

    operations = [
        migrations.RunSQL(
            "CREATE SCHEMA IF NOT EXISTS identity", reverse_sql=migrations.RunSQL.noop
        ),
        migrations.CreateModel(
            name="Role",
            fields=[
                (
                    "uuid",
                    models.UUIDField(
                        default=uuid.uuid4, primary_key=True, serialize=False
                    ),
                ),
                (
                    "role",
                    models.CharField(
                        choices=[("Пользователь", "User"), ("Администратор", "Admin")],
                        default="Пользователь",
                        verbose_name="Наименование роли",
                    ),
                ),
            ],
            options={
                "db_table": '"identity"."role"',
                "default_related_name": "role",
            },
        ),
        migrations.RunPython(insert_roles, reverse_code=migrations.RunPython.noop),
        migrations.CreateModel(
            name="User",
            fields=[
                ("password", models.CharField(max_length=128, verbose_name="password")),
                (
                    "last_login",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="last login"
                    ),
                ),
                (
                    "uuid",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                        verbose_name="Уникальный номер пользователя",
                    ),
                ),
                (
                    "login",
                    models.EmailField(
                        max_length=250, unique=True, verbose_name="Логин пользователя"
                    ),
                ),
                (
                    "role",
                    models.ForeignKey(on_delete=models.PROTECT, to="identity.role"),
                ),
            ],
            options={"db_table": '"identity"."users"'},
        ),
    ]
