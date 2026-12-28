from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar
from uuid import uuid4

from django.contrib.auth.base_user import BaseUserManager
from django.db.models import UUIDField, EmailField, ForeignKey, PROTECT
from django.contrib.auth.models import AbstractBaseUser
from django.utils.translation import gettext_lazy as _

from .role import Role
from common.database import Schema, get_schema


if TYPE_CHECKING:
    from uuid import UUID


class UserManager(BaseUserManager['User']):
    def create_user(self, login: str, password: str, **extra_fields) -> User:
        login = self.normalize_email(login).strip().lower()
        
        if not login:
            raise ValueError("Email is required")

        if "role" not in extra_fields:
            extra_fields["role"] = Role.objects.get(
                role=Role.RoleChoices.USER
            )

        user = self.model(
            login=login,
            **extra_fields
        )

        user.set_password(password)
        user.save(using=self._db)

        return user


class User(AbstractBaseUser):
    uuid: UUIDField[UUID, UUID] = UUIDField(
        verbose_name=_("Уникальный номер пользователя"),
        primary_key=True,
        editable=False,
        default=uuid4
    )

    login: EmailField[str, str] = EmailField(
        verbose_name=_("Логин пользователя"),
        unique=True,
        max_length=250
    )

    role: ForeignKey[Role, Role] = ForeignKey(
        to=Role,
        on_delete=PROTECT
    )

    objects: ClassVar[UserManager] = UserManager()

    USERNAME_FIELD = 'login'

    class Meta:
        db_table = get_schema(Schema.IDENTITY, "users")
        