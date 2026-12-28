import json
from functools import wraps

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods


class InvalidInput(ValueError):
    pass


def fail(message, status=400):
    """Возвращает ошибку API с сообщением в поле detail."""
    return JsonResponse({"detail": str(message)}, status=status)


def body(request):
    """Читает JSON-объект из запроса и ограничивает размер тела 64 КиБ."""
    if len(request.body) > 65536:
        raise InvalidInput("Слишком большой запрос.")
    try:
        value = json.loads(request.body)
    except (ValueError, UnicodeError):
        raise InvalidInput("Некорректный JSON.") from None
    if not isinstance(value, dict):
        raise InvalidInput("Ожидается объект JSON.")
    return value


def endpoint(methods, admin=False):
    """Ограничивает методы запроса и доступ к данным аккаунта."""

    def decorate(view):
        """Добавляет проверку сессии и отключает кеширование ответа."""

        @never_cache
        @require_http_methods(methods)
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            """Сверяет аккаунт и права пользователя до вызова обработчика."""
            if not request.user.is_authenticated:
                return fail("Необходимо войти.", 401)
            account = request.headers.get("X-Selena-Account")
            if account is not None and account != str(request.user.pk):
                return fail("Сессия изменилась. Повторите действие.", 401)
            if admin and not request.user.is_admin:
                return fail("Доступ запрещён.", 403)
            try:
                return view(request, *args, **kwargs)
            except InvalidInput as error:
                return fail(error)

        return wrapped

    return decorate
