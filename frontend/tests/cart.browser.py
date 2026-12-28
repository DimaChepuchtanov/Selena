"""Combined cart end-to-end regression against disposable CI stack."""
import os
import uuid
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get('SELENA_E2E_URL', 'http://localhost:5173')
PASSWORD = os.environ['SELENA_PROFILE_TEST_PASSWORD']
PRODUCT = os.environ['PROFILE_TEST_PRODUCT']


def login(page, email, password):
    page.goto(BASE+'/auth')
    page.get_by_label('Электронная почта').fill(email)
    page.get_by_label('Пароль', exact=True).fill(password)
    page.get_by_role('button', name='Войти →').click()
    expect(page.get_by_role('heading', name='Личный кабинет')).to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("SELENA_BROWSER_CHANNEL"))
    guest = browser.new_context()
    a = guest.new_page()
    a.goto(BASE+'/product/'+PRODUCT)
    a.get_by_role('button', name='Добавить в корзину').click()
    drawer = a.get_by_role('dialog', name='Корзина')
    expect(drawer.get_by_label('Количество Profile browser deck', exact=True)).to_have_text('1')
    drawer.get_by_role('link', name='Перейти в корзину').click()
    expect(a.get_by_role('heading', name='Ваша корзина')).to_be_visible()
    a.get_by_label('Выбрать Profile browser deck', exact=True).uncheck()
    expect(a.locator('.cart-summary .sz-cart-total')).to_contain_text('0')
    a.reload()
    expect(a.get_by_label('Выбрать Profile browser deck', exact=True)).not_to_be_checked()
    a.get_by_label('Выбрать всё', exact=True).check()
    b = guest.new_page()
    b.goto(BASE+'/cart')
    expect(b.get_by_label('Количество Profile browser deck', exact=True)).to_have_text('1')
    a.get_by_role('button', name='Увеличить количество Profile browser deck').click()
    expect(b.get_by_label('Количество Profile browser deck', exact=True)).to_have_text('2')
    b.set_viewport_size({'width':390,'height':844})
    assert b.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    a.get_by_role('button', name='Очистить корзину').click()
    a.get_by_role('button', name='Отмена', exact=True).click()
    expect(a.get_by_label('Количество Profile browser deck', exact=True)).to_have_text('2')
    a.get_by_role('button', name='Очистить корзину').click()
    a.get_by_role('button', name='Удалить все товары', exact=True).click()
    expect(b.get_by_text('В корзине пока нет товаров.')).to_be_visible()
    print('PASS guest standalone cart, selection, refresh, cross-tab, clear, mobile')
    guest.close()

    buyer = browser.new_context()
    a = buyer.new_page()
    login(a, 'profile-browser@example.com', PASSWORD)
    a.goto(BASE+'/cart')
    expect(a.get_by_label('Количество Profile browser deck', exact=True)).to_be_visible()
    b = buyer.new_page()
    b.goto(BASE+'/profile?tab=cart')
    expect(b.get_by_label('Количество Profile browser deck', exact=True)).to_be_visible()
    choice = a.get_by_label('Выбрать Profile browser deck', exact=True)
    mirror = b.get_by_label('Выбрать Profile browser deck', exact=True)
    def cart_row(data):
        return next(x for x in data['items'] if x['id'] == PRODUCT)

    def is_selection_response(response):
        return response.url.endswith('/api/profile/cart/') and response.request.method == 'PATCH'

    # Click and await the actual response, then assert both UI and persisted choice.
    for selected in (False, True):
        expect(choice).to_be_enabled()
        with a.expect_response(is_selection_response) as pending:
            choice.click()
        response = pending.value
        assert response.status == 200, response.text()
        assert cart_row(response.json())['selected'] is selected
        assert cart_row(a.request.get(BASE+'/api/profile/cart/').json())['selected'] is selected
        if selected:
            expect(choice).to_be_checked()
            expect(mirror).to_be_checked()
        else:
            expect(choice).not_to_be_checked()
            expect(mirror).not_to_be_checked()
        expect(choice).to_be_enabled()

    # A failed request must restore the confirmed selection and display the error.
    def reject_selection(route):
        if route.request.method == 'PATCH':
            route.fulfill(status=503, content_type='application/json',
                          body='{"detail":"Test selection failure"}')
        else:
            route.continue_()
    a.route('**/api/profile/cart/', reject_selection)
    with a.expect_response(is_selection_response) as rejected:
        choice.click()
    assert rejected.value.status == 503
    expect(a.get_by_role('alert')).to_contain_text('Test selection failure')
    expect(choice).to_be_checked()
    expect(choice).to_be_enabled()
    assert cart_row(a.request.get(BASE+'/api/profile/cart/').json())['selected'] is True
    a.unroute('**/api/profile/cart/', reject_selection)
    a.reload()
    expect(choice).to_be_checked()
    print('PASS authenticated selection, saved server state, cross-tab and failure rollback')
    # Concurrent independent requests are additive and a repeated token is not.
    csrf = a.request.get(BASE+'/user/csrf/').json()['csrfToken']
    key = str(uuid.uuid4())
    result = a.evaluate("""async ({csrf,key,product}) => {
      const call=token=>fetch('/api/profile/cart/items/'+product+'/',{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify({quantity:1,token})});
      const r=await Promise.all([call(key),call(key)]);return r.map(x=>x.status);
    }""", {'csrf':csrf,'key':key,'product':PRODUCT})
    assert result == [200,200], result
    rows = a.request.get(BASE+'/api/profile/cart/').json()['items']
    assert next(x for x in rows if x['id']==PRODUCT)['quantity']==3
    # Two distinct tokens must both apply, including when requests overlap.
    distinct = a.evaluate("""async ({csrf,product,keys}) => {
      const r=await Promise.all(keys.map(token=>fetch('/api/profile/cart/items/'+product+'/',{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify({quantity:1,token})})));
      return r.map(x=>x.status);
    }""", {'csrf':csrf,'product':PRODUCT,'keys':[str(uuid.uuid4()),str(uuid.uuid4())]})
    assert distinct == [200,200], distinct
    assert cart_row(a.request.get(BASE+'/api/profile/cart/').json())['quantity'] == 5
    a.reload()
    expect(a.get_by_label('Количество Profile browser deck', exact=True)).to_have_text('5')
    a.get_by_role('button',name='Корзина',exact=True).click()
    expect(a.get_by_role('dialog').get_by_label('Количество Profile browser deck',exact=True)).to_have_text('5')
    a.get_by_role('button',name='Закрыть',exact=True).click()
    a.get_by_role('button',name='Очистить корзину').click()
    a.get_by_role('button',name='Удалить все товары',exact=True).click()
    expect(b.get_by_text('В корзине пока нет товаров.')).to_be_visible()
    print('PASS authenticated cart, cross-tab selection, concurrent idempotency, drawer and clear')
    browser.close()
