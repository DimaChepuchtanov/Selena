"""End-to-end catalog regression on disposable CI Docker stack."""

import os
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("SELENA_E2E_URL", "http://localhost:5173")
PASSWORD = os.environ["SELENA_PROFILE_TEST_PASSWORD"]

with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("SELENA_BROWSER_CHANNEL"))
    context = browser.new_context()
    page = context.new_page()
    page.set_default_timeout(20000)
    page.goto(BASE + "/auth")
    page.get_by_label("Электронная почта").fill(
        os.environ.get("SELENA_TEST_ADMIN_EMAIL", "root@mail.ru")
    )
    page.get_by_label("Пароль", exact=True).fill(
        os.environ.get("SELENA_TEST_ADMIN_PASSWORD", "SelenaAdmin-2026!")
    )
    page.get_by_role("button", name="Войти →").click()
    expect(page.get_by_role("heading", name="Личный кабинет")).to_be_visible()
    page.goto(BASE + "/manage/catalogs")
    expect(page.get_by_role("heading", name="Каталоги", exact=True)).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="Карточки")).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="Аксессуары")).to_be_visible()
    expect(page.get_by_role("button", name="Создать каталог")).to_have_count(0)
    catalogs = page.request.get(BASE + "/api/catalog/").json()
    acc = next(c for c in catalogs if c["code"] == "accessories")["id"]
    csrf = page.request.get(BASE + "/user/csrf/").json()["csrfToken"]
    headers = {"X-CSRFToken": csrf, "Content-Type": "application/json"}

    def create(name, price, stock, published):
        """Создаёт товар через API администратора для проверки публичной витрины."""
        res = page.request.post(
            BASE + "/api/manage/products/",
            headers=headers,
            data={
                "name": name,
                "describe": "catalog-browser-search",
                "characteristics": [{"name": "Материал", "value": "Хлопок"}],
                "catalog": acc,
                "price": price,
                "stock": stock,
                "is_published": published,
            },
        )
        assert res.status == 201, res.text()
        return res.json()["uuid"]

    in_stock = create("Catalog browser pouch", 200, 3, True)
    out_stock = create("Catalog browser box", 100, 0, True)
    hidden = create("Catalog browser draft", 50, 1, False)
    page.goto(BASE + "/catalog?category=accessories")
    expect(page.get_by_role("heading", name="Catalog browser pouch")).to_be_visible()
    expect(page.get_by_role("heading", name="Catalog browser box")).to_be_visible()
    expect(page.get_by_role("heading", name="Catalog browser draft")).to_have_count(0)
    expect(page.get_by_role("heading", name="Profile browser deck")).to_have_count(0)
    page.get_by_label("Поиск товаров").fill("catalog-browser-search")
    page.get_by_label("Сортировка").select_option("price-asc")
    expect(page.locator(".product-card h3").first).to_have_text("Catalog browser box")
    page.get_by_label("Только в наличии").check()
    expect(page.locator(".product-card h3")).to_have_text(["Catalog browser pouch"])
    page.reload()
    expect(page.get_by_label("Только в наличии")).to_be_checked()
    expect(page.get_by_label("Поиск товаров")).to_have_value("catalog-browser-search")
    page.get_by_label("Поиск товаров").fill("no-such-product")
    expect(page.get_by_text("Пока ничего не найдено")).to_be_visible()
    page.get_by_role("button", name="Показать все товары").click()
    expect(page.get_by_role("heading", name="Profile browser deck")).to_be_visible()
    print("PASS fixed categories, search, stock, sort, reload, reset")
    page.goto(BASE + "/#catalog")
    expect(
        page.locator(".home-products").get_by_role(
            "heading", name="Profile browser deck"
        )
    ).to_be_visible()
    page.locator(".home-tabs").get_by_role("button", name="Аксессуары").click()
    expect(
        page.locator(".home-products").get_by_role(
            "heading", name="Catalog browser pouch"
        )
    ).to_be_visible()
    expect(
        page.locator(".home-products").get_by_role(
            "heading", name="Profile browser deck"
        )
    ).to_have_count(0)
    page.get_by_role("heading", name="Catalog browser box").get_by_role("link").click()
    expect(page).to_have_url(BASE + "/product/" + out_stock)
    expect(page.get_by_role("button", name="Нет в наличии")).to_be_disabled()
    expect(page.locator(".product-info h1")).to_have_text("Catalog browser box")
    expect(page.locator(".product-info .eyebrow")).to_have_text("АКСЕССУАРЫ")
    expect(page.locator(".product-characteristics")).to_contain_text("Материал")
    expect(page.locator(".product-characteristics")).to_contain_text("Хлопок")
    expect(page.locator(".product-info__lead")).to_have_count(0)
    expect(page.locator(".product-description__text")).to_have_text("catalog-browser-search")
    expect(page.get_by_text("catalog-browser-search", exact=True)).to_have_count(1)
    page.goto(BASE + "/product/" + hidden)
    expect(page.get_by_text("Товар не найден", exact=False)).to_be_visible()
    page.goto(BASE + "/catalog?category=accessories")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.get_by_role("heading", name="Catalog browser pouch")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    print("PASS live homepage, unpublished detail, out-of-stock, mobile")
    context.close()
    buyer = browser.new_context()
    page = buyer.new_page()
    page.goto(BASE + "/auth")
    page.get_by_label("Электронная почта").fill("profile-browser@example.com")
    page.get_by_label("Пароль", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Войти →").click()
    expect(page.get_by_role("heading", name="Личный кабинет")).to_be_visible()
    page.goto(BASE + "/product/" + in_stock)
    page.get_by_role("button", name="Добавить в корзину").click()
    expect(
        page.get_by_role("dialog").get_by_text("Catalog browser pouch", exact=True)
    ).to_be_visible()
    page.get_by_role("link", name="Открыть корзину в профиле").click()
    expect(
        page.get_by_label("Количество Catalog browser pouch", exact=True)
    ).to_have_text("1")
    print("PASS real catalog to authenticated profile cart")
    buyer.close()
    browser.close()
