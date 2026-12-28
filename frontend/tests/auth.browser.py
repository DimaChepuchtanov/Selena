"""Browser regression tests against the disposable CI Docker stack (not production)."""

import os
import re
import uuid
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("SELENA_E2E_URL", "http://localhost:5173")
EMAIL = f"auth-{uuid.uuid4().hex[:10]}@example.com"
PASSWORD = "BrowserAuth-2026!pass"


def auth_redirect(page, target="/profile"):
    """Проверяет возврат гостя к форме входа с исходным адресом."""
    expect(page).to_have_url(re.compile(r"/auth\?"))
    assert parse_qs(urlparse(page.url).query)["next"] == [target]
    expect(page.get_by_role("heading", name="С возвращением")).to_be_visible()
    expect(page.get_by_role("heading", name="Личный кабинет")).to_have_count(0)


def login(page, email, password):
    """Отправляет форму входа и проверяет лимит длины логина."""
    expect(page.get_by_label("Электронная почта")).to_have_attribute("maxlength", "250")
    page.get_by_label("Электронная почта").fill(email)
    page.get_by_label("Пароль", exact=True).fill(password)
    page.get_by_role("button", name="Войти →").click()


def register(page, email, password, confirmation):
    """Заполняет форму регистрации и подтверждает согласие."""
    expect(page.get_by_label("Электронная почта")).to_have_attribute("maxlength", "250")
    page.get_by_label("Электронная почта").fill(email)
    page.get_by_label("Пароль", exact=True).fill(password)
    page.get_by_label("Повторите пароль").fill(confirmation)
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Создать аккаунт →").click()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel=os.getenv("SELENA_BROWSER_CHANNEL"))
    context = browser.new_context()
    page = context.new_page()
    page.set_default_timeout(15000)

    page.goto(BASE + "/")
    page.get_by_role("button", name="Профиль", exact=True).click()
    auth_redirect(page)
    page.goto(BASE + "/profile")
    auth_redirect(page)
    print("PASS guest click and direct profile route")

    page.get_by_role("tab", name="Регистрация").click()
    register(page, EMAIL, PASSWORD, "DifferentPassword123!")
    expect(page.get_by_role("alert")).to_contain_text("Пароли не совпадают")
    register(page, EMAIL, PASSWORD, PASSWORD)
    expect(page).to_have_url(BASE + "/profile")
    expect(page.get_by_role("heading", name="Личный кабинет")).to_be_visible()
    expect(page.get_by_role("heading", name=EMAIL)).to_be_visible()
    me = page.request.get(BASE + "/api/me/").json()
    assert me["email"] == EMAIL
    assert me["role_code"] == "user"
    page.reload()
    expect(page.get_by_role("heading", name=EMAIL)).to_be_visible()
    page.goto(BASE + "/auth")
    expect(page).to_have_url(BASE + "/profile")
    print("PASS registration, session persistence, guest-only route")

    page.goto(BASE + "/manage")
    expect(page.get_by_role("heading", name="Доступ ограничен")).to_be_visible()
    assert page.request.get(BASE + "/api/manage/me/").status == 403
    page.get_by_role("link", name="Личный кабинет").click()
    page.get_by_role("button", name="Выйти из аккаунта").click()
    auth_redirect(page)
    assert page.request.get(BASE + "/api/me/").status == 401
    page.goto(BASE + "/profile")
    auth_redirect(page)
    print("PASS role restrictions and logout")

    page.get_by_role("tab", name="Регистрация").click()
    register(page, EMAIL, PASSWORD, PASSWORD)
    expect(page.get_by_role("alert")).to_contain_text("уже существует")
    page.get_by_role("tab", name="Вход").click()
    login(page, EMAIL, "WrongPassword123!")
    expect(page.get_by_role("alert")).to_contain_text("Неверный email или пароль")
    login(page, EMAIL, PASSWORD)
    expect(page).to_have_url(BASE + "/profile")
    print("PASS duplicate registration, wrong password, successful login")

    context.clear_cookies()
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    auth_redirect(page)
    page.route(
        "**/api/me/", lambda route: route.fulfill(status=503, body="unavailable")
    )
    page.goto(BASE + "/profile")
    expect(
        page.get_by_role("heading", name="Не удалось проверить авторизацию")
    ).to_be_visible()
    page.unroute("**/api/me/")
    page.get_by_role("button", name="Повторить").click()
    auth_redirect(page)
    print("PASS expired session and unavailable API")

    page.goto(BASE + "/auth?next=https%3A%2F%2Fevil.example")
    login(page, EMAIL, PASSWORD)
    expect(page).to_have_url(BASE + "/profile")
    page.get_by_role("button", name="Выйти из аккаунта").click()
    auth_redirect(page)
    page.goto(BASE + "/manage/catalogs")
    auth_redirect(page, "/manage/catalogs")
    login(
        page,
        os.environ.get("SELENA_TEST_ADMIN_EMAIL", "root@mail.ru"),
        os.environ.get("SELENA_TEST_ADMIN_PASSWORD", "SelenaAdmin-2026!"),
    )
    expect(page).to_have_url(BASE + "/manage/catalogs")
    expect(page.get_by_role("heading", name="Каталоги", exact=True)).to_be_visible()
    admin = page.request.get(BASE + "/api/manage/me/")
    assert admin.status == 200
    assert admin.json()["role_code"] == "admin"
    print("PASS safe redirect and admin deep link")
    browser.close()
