from django.conf import settings
from django.contrib.auth import login, logout
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .forms import CredentialsForm, LoginForm, RegisterForm
from .models import User


def _form_errors(form: CredentialsForm) -> JsonResponse:
    """Сериализует ошибки формы в общий для входа и регистрации формат."""
    return JsonResponse(
        {"ok": False, "errors": form.errors.get_json_data()}, status=400
    )


@never_cache
def profile_redirect(request):
    """Направляет посетителя старого адреса в личный кабинет или на форму входа."""
    target = "/profile" if request.user.is_authenticated else "/auth?next=%2Fprofile"
    return redirect(settings.FRONTEND_ORIGIN.rstrip("/") + target)


@never_cache
@require_GET
def csrf_view(request):
    """Выдаёт CSRF-токен для следующего запроса клиента."""
    return JsonResponse({"csrfToken": get_token(request)})


@never_cache
@require_GET
def current_user_view(request):
    """Возвращает данные текущего пользователя или 401 для гостя."""
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)
    return JsonResponse(
        {
            "uuid": str(user.pk),
            "login": user.login,
            "email": user.login,
            "role": user.get_role_display(),
            "role_code": user.role,
        }
    )


@require_POST
def login_view(request):
    """Открывает сессию и применяет выбранный срок её действия."""
    form = LoginForm(request.POST, request=request)
    if not form.is_valid():
        return _form_errors(form)

    login(request, form.get_user())
    request.session.set_expiry(None if form.cleaned_data["remember"] else 0)
    return JsonResponse({"ok": True})


@require_POST
def register_view(request):
    """Регистрирует пользователя и открывает сессию после успешного сохранения."""
    form = RegisterForm(request.POST)
    if not form.is_valid():
        return _form_errors(form)

    try:
        with transaction.atomic():
            user = form.save()
    except IntegrityError:
        if not User.objects.filter(login__iexact=form.cleaned_data["email"]).exists():
            raise
        form.add_error("email", form.duplicate_email_error())
        return _form_errors(form)

    login(request, user)
    return JsonResponse({"ok": True})


@require_POST
def logout_view(request):
    """Завершает текущую сессию и удаляет её данные."""
    logout(request)
    return JsonResponse({"ok": True})
