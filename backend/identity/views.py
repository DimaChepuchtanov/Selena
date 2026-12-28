from django.contrib.auth import login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from backend.identity.forms import LoginForm, RegisterForm


def accepts_json(request):
    return "application/json" in request.headers.get("Accept", "")


@require_GET
def csrf_view(request):
    return JsonResponse({"csrfToken": get_token(request)})


@never_cache
@require_GET
def current_user_view(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)

    user = request.user
    return JsonResponse({
        "uuid": str(user.pk),
        "login": user.login,
        "email": user.login,
        "role": user.role.role,
    })


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.method == "GET":
        return redirect("/auth")

    form = LoginForm(request.POST, request=request)
    if form.is_valid():
        login(request, form.get_user())
        if not form.cleaned_data["remember"]:
            request.session.set_expiry(0)
        if accepts_json(request):
            return JsonResponse({"ok": True})
        return redirect("/profile/")

    if accepts_json(request):
        return JsonResponse({"ok": False, "errors": form.errors.get_json_data()}, status=400)
    return redirect("/auth")


@require_http_methods(["GET", "POST"])
def register_view(request):
    if request.method == "GET":
        return redirect("reg/")

    form = RegisterForm(request.POST)
    if form.is_valid():
        user = form.save()
        login(request, user)
        if accepts_json(request):
            return JsonResponse({"ok": True})
        return redirect("/profile/")

    if accepts_json(request):
        return JsonResponse({"ok": False, "errors": form.errors.get_json_data()}, status=400)
    return redirect("reg/")


@require_POST
def logout_view(request):
    logout(request)
    if accepts_json(request):
        return JsonResponse({"ok": True})
    return redirect("/user/auth/")
