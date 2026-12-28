from django.contrib.auth.hashers import make_password
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase

LEGACY = ("identity", "0008_create_development_test_users")
INLINE = ("identity", "0009_store_user_role")


class IdentityMigrationTests(TestCase):
    def test_user_is_available_to_swappable_dependencies(self):
        """Проверяет доступность модели пользователя при создании первой внешней связи."""
        state = MigrationLoader(None).project_state([("delivery", "0001_initial")])
        self.assertIn(("identity", "user"), state.models)

    def test_user_roles_round_trip_without_changing_accounts(self):
        """Проверяет сохранность аккаунтов и прав при переносе ролей и откате."""
        old = MigrationExecutor(connection).migrate([LEGACY]).apps
        roles = old.get_model("identity", "Role").objects
        users = old.get_model("identity", "User").objects
        expected = {}
        labels = {"user": "Пользователь", "admin": "Администратор"}
        for code, label in labels.items():
            user = users.create(
                login=f"migration-{code}@example.org",
                password=make_password(None),
                role=roles.get(role=label),
            )
            expected[user.pk] = (user.login, user.password, code)
        connection.check_constraints()

        new = MigrationExecutor(connection).migrate([INLINE]).apps
        migrated = new.get_model("identity", "User").objects
        for pk, details in expected.items():
            user = migrated.get(pk=pk)
            self.assertEqual((user.login, user.password, user.role), details)
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('identity.role')")
            self.assertEqual(cursor.fetchone(), (None,))

        restored = MigrationExecutor(connection).migrate([LEGACY]).apps
        legacy_users = restored.get_model("identity", "User").objects
        for pk, (_, _, code) in expected.items():
            self.assertEqual(legacy_users.get(pk=pk).role.role, labels[code])
