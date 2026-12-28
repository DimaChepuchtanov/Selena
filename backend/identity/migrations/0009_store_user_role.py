from django.db import migrations, models

ROLES = [("user", "Пользователь"), ("admin", "Администратор")]


def copy_role_codes(apps, schema_editor):
    """Переносит роли в записи пользователей и останавливает миграцию при неизвестной роли."""
    alias = schema_editor.connection.alias
    users = apps.get_model("identity", "User").objects.using(alias)
    roles = apps.get_model("identity", "Role").objects.using(alias)
    for code, label in ROLES:
        users.filter(role_id__in=roles.filter(role=label).values("pk")).update(
            role_code=code
        )
    if users.filter(role_code__isnull=True).exists():
        raise ValueError("Cannot migrate users with unrecognized roles.")
    # PostgreSQL must finish deferred FK checks before the following ALTER TABLE.
    schema_editor.connection.check_constraints()


def restore_role_links(apps, schema_editor):
    """Восстанавливает справочник и связи пользователей с ролями при откате."""
    alias = schema_editor.connection.alias
    users = apps.get_model("identity", "User").objects.using(alias)
    roles = apps.get_model("identity", "Role").objects.using(alias)
    for code, label in ROLES:
        role = roles.create(role=label)
        users.filter(role_code=code).update(role_id=role.pk)
    schema_editor.connection.check_constraints()


class Migration(migrations.Migration):
    dependencies = [("identity", "0008_create_development_test_users")]

    operations = [
        # On rollback Django must recreate the FK before restoring its values.
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.ForeignKey(
                null=True, on_delete=models.PROTECT, to="identity.role"
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="role_code",
            field=models.CharField(max_length=5, null=True),
        ),
        migrations.RunPython(copy_role_codes, reverse_code=restore_role_links),
        migrations.RemoveField(model_name="user", name="role"),
        migrations.DeleteModel(name="Role"),
        migrations.RenameField(
            model_name="user", old_name="role_code", new_name="role"
        ),
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(max_length=5, choices=ROLES, default="user"),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(role__in=["user", "admin"]),
                name="identity_user_role_valid",
            ),
        ),
    ]
