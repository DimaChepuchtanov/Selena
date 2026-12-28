from django.contrib.auth import login, logout
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .forms import LoginForm, RegisterForm


@never_cache
@require_GET
def csrf_view(request):
    return JsonResponse({
        "csrfToken": get_token(request)
    })


@never_cache
@require_GET
def current_user_view(request):
    if not request.user.is_authenticated:
        return JsonResponse(
            {"detail": "Authentication required."},
            status=401
        )

    user = request.user

    return JsonResponse({
        "uuid": str(user.pk),
        "login": user.login,
        "email": user.login,
        "role": user.role.role,
    })


@require_POST
def login_view(request):
    form = LoginForm(request.POST, request=request)

    if not form.is_valid():
        return JsonResponse({
            "ok": False,
            "errors": form.errors.get_json_data()
        }, status=400)

    login(request, form.get_user())

    if not form.cleaned_data["remember"]:
        request.session.set_expiry(0)

    return JsonResponse({"ok": True})


@require_POST
def register_view(request):
    form = RegisterForm(request.POST)

    if not form.is_valid():
        return JsonResponse({
            "ok": False,
            "errors": form.errors.get_json_data()
        }, status=400)

    try:
        with transaction.atomic():
            user = form.save()

    except IntegrityError:
        if not form.cleaned_data.get("email"):
            raise

        from .models import User

        if not User.objects.filter(
            login__iexact=form.cleaned_data["email"]
        ).exists():
            raise

        return JsonResponse({
            "ok": False,
            "errors": {
                "email": [{
                    "message": "Пользователь уже существует.",
                    "code": "unique"
                }]
            }
        }, status=400)

    login(request, user)

    return JsonResponse({"ok": True})


@require_POST
def logout_view(request):
    logout(request)

    return JsonResponse({"ok": True})
