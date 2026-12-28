from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import User


class CredentialsForm(forms.Form):
    email = forms.EmailField(
        label="Электронная почта", max_length=User.LOGIN_MAX_LENGTH
    )
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput, strip=False)

    def clean_email(self) -> str:
        """Приводит email к формату, в котором он хранится в базе."""
        return User.objects.normalize_email(self.cleaned_data["email"])


class RegisterForm(CredentialsForm):
    password_confirm = forms.CharField(
        label="Повторите пароль", widget=forms.PasswordInput, strip=False
    )
    agreement = forms.BooleanField(label="Согласие на обработку персональных данных")

    @staticmethod
    def duplicate_email_error() -> ValidationError:
        """Создаёт единую ошибку для занятого адреса, в том числе при одновременной регистрации."""
        return ValidationError(
            "Пользователь с таким email уже существует.", code="unique"
        )

    def clean_email(self) -> str:
        """Проверяет доступность адреса без учёта регистра."""
        email = super().clean_email()
        if User.objects.filter(login__iexact=email).exists():
            raise self.duplicate_email_error()
        return email

    def clean(self):
        """Сверяет подтверждение и проверяет пароль с учётом логина."""
        data = super().clean() or {}
        password = data.get("password")
        confirmation = data.get("password_confirm")
        if password and confirmation and password != confirmation:
            self.add_error("password_confirm", "Пароли не совпадают.")

        if password:
            try:
                validate_password(password, user=User(login=data.get("email", "")))
            except ValidationError as error:
                self.add_error("password", error)
        return data

    def save(self) -> User:
        """Создаёт пользователя только по данным проверенной формы."""
        if not self.is_valid():
            raise ValueError("Форма содержит ошибки.")
        return User.objects.create_user(
            login=self.cleaned_data["email"],
            password=self.cleaned_data["password"],
        )


class LoginForm(CredentialsForm):
    remember = forms.BooleanField(required=False, label="Запомнить меня")

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.user: AbstractBaseUser | None = None

    def clean(self):
        """Проверяет учётные данные и сохраняет найденного пользователя."""
        data = super().clean() or {}
        if data.get("email") and data.get("password"):
            self.user = authenticate(
                request=self.request, login=data["email"], password=data["password"]
            )
            if self.user is None:
                raise ValidationError("Неверный email или пароль", code="invalid_login")
        return data

    def get_user(self) -> AbstractBaseUser:
        """Возвращает пользователя после успешной аутентификации."""
        if self.user is None:
            raise ValueError("Пользователь не прошёл аутентификацию.")
        return self.user
