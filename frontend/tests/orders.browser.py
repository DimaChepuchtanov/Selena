"""Optional local Playwright acceptance test; not an automatic docker-smoke job.
Run against a fresh development stack with seed_profile_browser fixtures.
"""
import os
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get('SELENA_E2E_URL', 'http://localhost:5173')
PASSWORD = os.environ['SELENA_PROFILE_TEST_PASSWORD']
PRODUCT = os.environ['PROFILE_TEST_PRODUCT']

with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("SELENA_BROWSER_CHANNEL"))
    page = browser.new_page()
    page.goto(BASE + '/checkout')
    expect(page.get_by_label('Электронная почта')).to_be_visible()
    page.get_by_label('Электронная почта').fill('profile-other@example.com')
    page.get_by_label('Пароль', exact=True).fill(PASSWORD)
    page.get_by_role('button', name='Войти →').click()
    expect(page.get_by_role('heading', name='Оформление заказа')).to_be_visible()
    page.goto(BASE + '/product/' + PRODUCT)
    page.get_by_role('button', name='Добавить в корзину').click()
    drawer = page.get_by_role('dialog', name='Корзина')
    expect(drawer.get_by_label('Количество Profile browser deck', exact=True)).to_have_text('1')
    drawer.get_by_role('link', name='Перейти в корзину').click()
    page.get_by_role('link', name='Оформить заказ').click()
    page.locator('input[name=fio]').fill('Checkout Buyer')
    page.locator('input[name=phone]').fill('+79001234567')
    page.locator('input[name=city]').fill('Perm')
    page.locator('input[name=delivery_point]').fill('PER1')
    page.get_by_label('Комментарий к заказу').fill('Test checkout')
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.get_by_role('button', name='Отправить заявку').click()
    expect(page.get_by_role('heading', name='Ваш заказ')).to_be_visible()
    page.get_by_role('link', name='Мои заказы').click()
    expect(page.get_by_role('button', name='Отменить заказ')).to_be_visible()
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Отменить заказ').click()
    expect(page.get_by_text('Активных заказов пока нет')).to_be_visible()
    page.get_by_role('button', name='История заказов').click()
    expect(page.get_by_text('Отменён', exact=True)).to_be_visible()
    browser.close()
    print('PASS checkout authentication, order creation, mobile, profile and cancellation')
