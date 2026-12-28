from __future__ import annotations

from typing import ClassVar
from uuid import uuid4

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.database import Schema, get_schema


class UserManager(BaseUserManager["User"]):
    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        """Убирает пробелы по краям адреса и приводит весь логин к нижнему регистру."""
        return super().normalize_email(email).strip().lower()

    def create_user(self, login: str, password: str, **extra_fields) -> User:
        """Сохраняет пользователя с нормализованным логином и хешем пароля."""
        login = self.normalize_email(login)
        if not login:
            raise ValueError("Email is required")
        if len(login) > User.LOGIN_MAX_LENGTH:
            raise ValueError("Email is too long")

        user = self.model(login=login, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    class Role(models.TextChoices):
        USER = "user", "Пользователь"
        ADMIN = "admin", "Администратор"

    LOGIN_MAX_LENGTH = 250
    USERNAME_FIELD = "login"
    EMAIL_FIELD = "login"

    uuid = models.UUIDField(
        verbose_name=_("Уникальный номер пользователя"),
        primary_key=True,
        editable=False,
        default=uuid4,
    )
    login = models.EmailField(
        verbose_name=_("Логин пользователя"),
        unique=True,
        max_length=LOGIN_MAX_LENGTH,
    )
    role = models.CharField(max_length=5, choices=Role.choices, default=Role.USER)
    objects: ClassVar[UserManager] = UserManager()

    @property
    def is_admin(self) -> bool:
        """Проверяет право пользователя на доступ к управлению магазином."""
        return self.role == self.Role.ADMIN

    class Meta(AbstractBaseUser.Meta):
        db_table = get_schema(Schema.IDENTITY, "users")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=["user", "admin"]),
                name="identity_user_role_valid",
            ),
        ]
