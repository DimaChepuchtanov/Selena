"""End-to-end catalog regression on an isolated development stack."""

import os
from contextlib import ExitStack
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("SELENA_E2E_URL", "http://localhost:5173")
PASSWORD = os.environ["SELENA_PROFILE_TEST_PASSWORD"]

with sync_playwright() as p, ExitStack() as cleanup:
    browser = p.chromium.launch(channel=os.getenv("SELENA_BROWSER_CHANNEL"))
    cleanup.callback(browser.close)
    context = browser.new_context()
    cleanup.callback(context.close)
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

    collection = BASE + "/api/manage/products/"

    def track_product(response):
        assert response.status == 201, response.text()
        product_id = response.json()["uuid"]
        cleanup.callback(
            context.request.delete, collection + product_id + "/", headers=headers
        )
        return product_id

    def create(name, price, stock):
        """Создаёт товар через API администратора для проверки публичной витрины."""
        res = page.request.post(
            collection,
            headers=headers,
            data={
                "name": name,
                "describe": "catalog-browser-search",
                "characteristics": [{"name": "Материал", "value": "Хлопок"}],
                "catalog": acc,
                "price": price,
                "stock": stock,
                "is_published": True,
            },
        )
        return track_product(res)

    in_stock = create("Catalog browser pouch", 200, 3)
    out_stock = create("Catalog browser box", 100, 0)

    page.get_by_role("link", name="Добавить товар").click()
    name = page.get_by_label("Название товара", exact=True)
    name.fill("CATALOG BROWSER POUCH")
    page.get_by_role("combobox", name="Каталог").select_option(str(acc))
    page.get_by_label("Цена, ₽").fill("50")
    stock_field = page.get_by_label("Остаток, шт.")
    stock_field.fill("1")
    save_draft = page.get_by_role("button", name="Сохранить черновик")
    save_draft.click()
    expect(page.get_by_role("alert")).to_contain_text(
        "с таким названием уже существует"
    )
    name.fill("Catalog browser draft")
    with page.expect_response(
        lambda r: r.request.method == "POST" and r.url == collection
    ) as created:
        save_draft.click()
    hidden = track_product(created.value)
    editor = BASE + f"/manage/products/{hidden}/edit"
    expect(page).to_have_url(editor)
    expect(name).to_have_value("Catalog browser draft")
    assert page.request.get(BASE + f"/api/catalog/products/{hidden}/").status == 404
    print("PASS duplicate rejection and draft creation")

    page.goto(BASE + f"/manage/products/{in_stock}/edit")
    expect(stock_field).to_have_value("3")
    endpoint = BASE + f"/api/manage/products/{in_stock}/"
    changed = page.request.patch(endpoint, headers=headers, data={"stock": 2})
    assert changed.ok, changed.text()
    page.get_by_label("Описание и история создания").fill(
        "catalog-browser-search (edited)"
    )
    page.get_by_role("button", name="Сохранить и опубликовать").click()
    expect(page.get_by_text("Товар сохранён.", exact=False)).to_be_visible()
    expect(stock_field).to_have_value("2")
    saved = page.request.get(endpoint).json()
    assert (
        saved["stock"] == 2 and saved["describe"] == "catalog-browser-search (edited)"
    )
    print("PASS product edit preserves a concurrent stock change")

    page.goto(editor)
    assets = Path(__file__).resolve().parents[1] / "public"
    upload = page.locator('.manage-upload input[type="file"]')
    upload.set_input_files([assets / "favicon-16x16.png", assets / "favicon-32x32.png"])
    page.get_by_role("radio", name="Главная обложка").nth(1).check()
    publish = page.get_by_label("Опубликовать после сохранения")
    publish.check()
    page.get_by_role("button", name="Сохранить и опубликовать").click()
    expect(page.get_by_text("Товар сохранён.", exact=False)).to_be_visible()
    page.goto(BASE + "/product/" + hidden)
    main_photo = page.locator(".gallery__main img")
    expect(main_photo).to_have_js_property("naturalWidth", 32)
    page.get_by_role("button", name="Следующее фото").click()
    expect(main_photo).to_have_js_property("naturalWidth", 16)

    page.goto(editor)
    publish.uncheck()
    upload.set_input_files(
        {"name": "bad.png", "mimeType": "image/png", "buffer": b"invalid"}
    )
    save_draft.click()
    expect(page.get_by_role("alert")).to_contain_text("Не удалось завершить сохранение")
    assert page.request.get(BASE + f"/api/catalog/products/{hidden}/").status == 404
    print("PASS photo upload, cover selection, gallery, unpublish on failed upload")

    page.goto(BASE + "/catalog?category=accessories")
    expect(page.get_by_role("heading", name="Catalog browser pouch")).to_be_visible()
    expect(page.get_by_role("heading", name="Catalog browser box")).to_be_visible()
    expect(page.get_by_role("heading", name="Catalog browser draft")).to_have_count(0)
    expect(page.get_by_role("heading", name="Profile browser deck")).to_have_count(0)
    search = page.get_by_label("Поиск товаров")
    search.press_sequentially("catalog-browser-search")
    expect(search).to_have_value("catalog-browser-search")
    page.get_by_label("Сортировка").select_option("price-asc")
    expect(page.locator(".product-card h3").first).to_have_text("Catalog browser box")
    page.get_by_label("Только в наличии").click()
    expect(page.get_by_label("Только в наличии")).to_be_checked()
    expect(page.locator(".product-card h3")).to_have_text(["Catalog browser pouch"])
    page.reload()
    expect(page.get_by_label("Только в наличии")).to_be_checked()
    expect(page.get_by_label("Поиск товаров")).to_have_value("catalog-browser-search")
    filtered_url = page.url
    page.get_by_role("heading", name="Catalog browser pouch").get_by_role(
        "link"
    ).click()
    expect(page).to_have_url(BASE + "/product/" + in_stock)
    page.locator(".back-link").click()
    expect(page).to_have_url(filtered_url)
    expect(page.get_by_label("Сортировка")).to_have_value("price-asc")
    expect(page.locator(".product-card h3")).to_have_text(["Catalog browser pouch"])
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
    expect(page.locator(".product-description__text")).to_have_text(
        "catalog-browser-search"
    )
    expect(page.get_by_text("catalog-browser-search", exact=True)).to_have_count(1)
    page.goto(BASE + "/product/" + hidden)
    expect(page.get_by_text("Товар не найден", exact=False)).to_be_visible()
    page.goto(BASE + "/catalog?category=accessories")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.get_by_role("heading", name="Catalog browser pouch")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    print("PASS live homepage, unpublished detail, out-of-stock, mobile")
    buyer = browser.new_context()
    cleanup.callback(buyer.close)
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
