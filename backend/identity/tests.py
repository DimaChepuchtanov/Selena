"""Authentication and navigation regression tests for Selena Znaju."""

import os
from unittest.mock import patch

from django import forms
from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.test import Client, TestCase

from .forms import LoginForm, RegisterForm
from .models import User


class AuthenticationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        """Создаёт покупателя для проверок входа и прав доступа."""
        cls.customer = User.objects.create_user(
            login="buyer@example.com",
            password="SafePassword-2026!",
        )

    def test_seeded_test_accounts_are_present_with_correct_roles_and_passwords(self):
        """Проверяет роли и пароли тестовых аккаунтов и их отсутствие в production."""
        if settings.SETTINGS_MODULE.endswith(".prod"):
            # Public deployments must never seed predictable development users.
            self.assertFalse(User.objects.filter(login="root@mail.ru").exists())
            self.assertFalse(User.objects.filter(login="user@mail.ru").exists())
            return

        admin = User.objects.get(login="root@mail.ru")
        customer = User.objects.get(login="user@mail.ru")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertEqual(customer.role, User.Role.USER)

        self.assertTrue(
            admin.check_password(
                os.environ.get("SELENA_TEST_ADMIN_PASSWORD", "SelenaAdmin-2026!")
            )
        )
        self.assertTrue(
            customer.check_password(
                os.environ.get("SELENA_TEST_USER_PASSWORD", "SelenaUser-2026!")
            )
        )

        self.client.force_login(admin)
        self.assertEqual(self.client.get("/api/manage/me/").status_code, 200)
        self.client.force_login(customer)
        self.assertEqual(self.client.get("/api/manage/me/").status_code, 403)

    def test_csrf_endpoint_sets_cookie(self):
        """Проверяет выдачу CSRF-токена вместе с cookie."""
        response = self.client.get("/user/csrf/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("csrfToken", response.json())
        self.assertIn("csrftoken", response.cookies)

    def test_csrf_is_enforced_on_registration(self):
        """Отклоняет регистрацию без подтверждения CSRF."""
        client = Client(enforce_csrf_checks=True)
        response = client.post(
            "/user/reg/",
            {
                "email": "new@example.com",
                "password": "SafePassword-2026!",
                "password_confirm": "SafePassword-2026!",
                "agreement": "on",
            },
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_valid_registration_creates_hashed_password_and_session(self):
        """Проверяет сохранение хеша, роль покупателя и автоматический вход."""
        payload = {
            "email": "new@example.com",
            "password": "SafePassword-2026!",
            "password_confirm": "SafePassword-2026!",
            "agreement": "on",
        }
        response = self.client.post(
            "/user/reg/", payload, HTTP_ACCEPT="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        user = User.objects.get(login="new@example.com")
        self.assertTrue(user.check_password(payload["password"]))
        self.assertEqual(user.role, User.Role.USER)
        self.assertEqual(self.client.get("/api/me/").status_code, 200)

    def test_registration_rejects_duplicate_and_mismatch(self):
        """Проверяет отказ при занятом адресе и несовпадающих паролях."""
        response = self.client.post(
            "/user/reg/",
            {
                "email": "buyer@example.com",
                "password": "SafePassword-2026!",
                "password_confirm": "SafePassword-2026!",
                "agreement": "on",
            },
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json()["errors"])

        response = self.client.post(
            "/user/reg/",
            {
                "email": "another@example.com",
                "password": "SafePassword-2026!",
                "password_confirm": "wrong-password",
                "agreement": "on",
            },
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_login_success_wrong_password_logout(self):
        """Проверяет вход, завершение сессии и отказ при неверном пароле."""
        response = self.client.post(
            "/user/auth/",
            {
                "email": "buyer@example.com",
                "password": "SafePassword-2026!",
                "remember": "on",
            },
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        self.assertEqual(
            self.client.get("/api/me/").json()["login"], "buyer@example.com"
        )

        response = self.client.post("/user/logout/", HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/me/").status_code, 401)

        response = self.client.post(
            "/user/auth/",
            {
                "email": "buyer@example.com",
                "password": "wrong",
            },
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("errors", response.json())

    def test_login_csrf_cookie_required(self):
        """Проверяет вход с парой из CSRF-токена и cookie."""
        client = Client(enforce_csrf_checks=True)
        csrf = client.get("/user/csrf/").json()["csrfToken"]
        response = client.post(
            "/user/auth/",
            {
                "email": "buyer@example.com",
                "password": "SafePassword-2026!",
            },
            HTTP_ACCEPT="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 200)

    def test_auth_endpoints_require_post(self):
        """Проверяет, что запросы GET не меняют состояние сессии."""
        for url in ("/user/auth/", "/user/reg/", "/user/logout/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 405)
                self.assertEqual(response["Allow"], "POST")

    def test_legacy_pages_redirect_to_frontend(self):
        """Проверяет перенаправление устаревших адресов на фронтенд."""
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get("/catalog/").status_code, 302)
        self.assertEqual(self.client.get("/profile/").status_code, 302)

    def test_customer_cannot_access_management(self):
        """Проверяет запрет доступа покупателя к управлению магазином."""
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get("/api/manage/me/").status_code, 403)
        self.assertEqual(self.client.get("/api/manage/products/").status_code, 403)

    def test_admin_can_access_management(self):
        """Проверяет доступ администратора к управлению магазином."""
        administrator = User.objects.create_user(
            login="admin@example.com",
            password="SafePassword-2026!",
            role=User.Role.ADMIN,
        )
        self.client.force_login(administrator)
        self.assertEqual(self.client.get("/api/manage/me/").status_code, 200)
        self.assertEqual(self.client.get("/api/manage/products/").status_code, 200)

    def test_no_plaintext_seed_passwords(self):
        """Исключает хранение прежних тестовых паролей открытым текстом."""
        for name, password in (("root@mail.ru", "root"), ("user@mail.ru", "user")):
            self.assertFalse(
                User.objects.filter(login=name, password=password).exists()
            )

    def test_admin_role_has_stable_code_and_display_label(self):
        """Сверяет код и название роли в обоих ответах о пользователе."""
        admin = User.objects.create_user(
            login="manager@example.com", password="Example-726!", role=User.Role.ADMIN
        )
        self.client.force_login(admin)
        for url in ("/api/me/", "/api/manage/me/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["role_code"], "admin")
                self.assertEqual(response.json()["role"], "Администратор")

    def test_invalid_role_is_rejected_by_database(self):
        """Проверяет ограничение на допустимые роли при прямом обновлении строки."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=self.customer.pk).update(role="other")

    def test_login_resets_previous_session_expiry(self):
        """Проверяет переключение срока действия при повторном входе в тот же аккаунт."""
        for remember, browser_close in (("", True), ("1", False), ("", True)):
            with self.subTest(remember=remember):
                response = self.client.post(
                    "/user/auth/",
                    {
                        "email": " BUYER@Example.com ",
                        "password": "SafePassword-2026!",
                        "remember": remember,
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    self.client.session.get_expire_at_browser_close(), browser_close
                )

    def test_password_spaces_are_significant(self):
        """Проверяет сохранение крайних пробелов при регистрации и входе."""
        password = "  Long passphrase-2026! "
        data = {"email": "space@example.org", "password": password, "agreement": "on"}
        response = self.client.post(
            "/user/reg/", {**data, "password_confirm": password.strip()}
        )
        self.assertIn("password_confirm", response.json()["errors"])
        response = self.client.post(
            "/user/reg/", {**data, "password_confirm": password}
        )
        self.assertEqual(response.status_code, 200)
        self.client.logout()
        self.assertEqual(
            self.client.post(
                "/user/auth/", {**data, "password": password.strip()}
            ).status_code,
            400,
        )
        self.assertEqual(self.client.post("/user/auth/", data).status_code, 200)

    def test_password_is_checked_against_custom_login_field(self):
        """Проверяет отказ, если пароль совпадает с логином."""
        email = "test-person-601@example.org"
        response = self.client.post(
            "/user/reg/",
            {
                "email": email,
                "password": email,
                "password_confirm": email,
                "agreement": "on",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["errors"]["password"][0]["code"], "password_too_similar"
        )

    def test_login_length_is_shared_by_forms_and_model(self):
        """Сверяет ограничения длины логина в формах, модели и менеджере."""
        limit = User.LOGIN_MAX_LENGTH
        login = User._meta.get_field("login")
        if not isinstance(login, models.EmailField):
            self.fail("User.login должен быть полем EmailField")
        self.assertEqual(login.max_length, limit)
        for form in (LoginForm, RegisterForm):
            email = form.base_fields["email"]
            if not isinstance(email, forms.EmailField):
                self.fail(f"{form.__name__}.email должен быть полем EmailField")
            self.assertEqual(email.max_length, limit)
        with self.assertRaises(ValueError):
            User.objects.create_user(
                login="a" * limit + "@example.org", password="Example-123!"
            )

    def test_duplicate_email_has_one_error_before_and_after_validation(self):
        """Сравнивает ошибки дубликата при проверке формы и при вставке записи."""
        data = {
            "email": " Buyer@EXAMPLE.COM ",
            "password": "Lunar-Maple-9364!",
            "password_confirm": "Lunar-Maple-9364!",
            "agreement": "on",
        }
        existing = self.client.post("/user/reg/", data)
        self.assertEqual(existing.status_code, 400)
        self.assertEqual(existing.json()["errors"]["email"][0]["code"], "unique")
        # Simulate another request committing between validation and INSERT.
        with patch.object(
            RegisterForm, "clean_email", return_value=self.customer.login
        ):
            raced = self.client.post("/user/reg/", data)
        self.assertEqual(raced.status_code, 400)
        self.assertEqual(raced.json(), existing.json())
        self.assertEqual(User.objects.filter(login=self.customer.login).count(), 1)

    def test_unrelated_integrity_error_is_not_a_duplicate_email(self):
        """Проверяет, что другие нарушения целостности не маскируются ошибкой email."""
        data = {
            "email": "unrelated@example.com",
            "password": "Lunar-Maple-9364!",
            "password_confirm": "Lunar-Maple-9364!",
            "agreement": "on",
        }
        with patch.object(
            RegisterForm, "save", side_effect=IntegrityError("unexpected")
        ):
            with self.assertRaisesMessage(IntegrityError, "unexpected"):
                self.client.post("/user/reg/", data)

    def test_registration_normalizes_email_and_assigns_default_role(self):
        """Проверяет нормализацию адреса и игнорирование роли из запроса."""
        response = self.client.post(
            "/user/reg/",
            {
                "email": " Mixed.Case@EXAMPLE.ORG ",
                "password": "Lunar-Maple-9364!",
                "password_confirm": "Lunar-Maple-9364!",
                "agreement": "on",
                "role": "admin",
            },
        )
        self.assertEqual(response.status_code, 200)
        profile = self.client.get("/api/me/").json()
        self.assertEqual(profile["email"], "mixed.case@example.org")
        self.assertEqual(profile["role_code"], "user")
        self.assertEqual(profile["role"], "Пользователь")
        self.assertEqual(self.client.get("/api/manage/me/").status_code, 403)
