"""Production-image browser acceptance, disposable CI database only.

No real customer data, carrier or bot credentials. HTTP loopback tests do not
replace live TLS/webhook acceptance.
"""
import io
import os
import re
from PIL import Image
from playwright.sync_api import sync_playwright, expect

expect.set_options(timeout=20000)
BASE=os.environ['SELENA_E2E_URL']
PASSWORD=os.environ['SELENA_RELEASE_TEST_PASSWORD']
ADMIN='release-admin@example.test'
BUYER='release-buyer@example.test'

def login(page,email):
    page.goto(BASE+'/auth')
    page.get_by_label('Электронная почта').fill(email)
    page.get_by_label('Пароль',exact=True).fill(PASSWORD)
    page.get_by_role('button',name='Войти →').click()
    expect(page.get_by_role('heading',name='Личный кабинет')).to_be_visible()

def mutate(page,method,path,data=None,multipart=None,expected=200):
    csrf=page.request.get(BASE+'/user/csrf/').json()['csrfToken']
    kwargs={'headers':{'X-CSRFToken':csrf,'Accept':'application/json'}}
    if data is not None: kwargs['data']=data
    if multipart is not None: kwargs['multipart']=multipart
    response=page.request.fetch(BASE+path,method=method,**kwargs)
    assert response.status==expected, (path,response.status,response.text()[:400])
    return response.json() if expected!=204 else None

def status(page,order_id,expected):
    data=page.request.get(BASE+'/api/profile/orders/'+order_id+'/').json()
    assert data['status']==expected,data['status']
    return data

with sync_playwright() as p:
    browser=p.chromium.launch()
    admin=browser.new_page()
    buyer=browser.new_page(viewport={'width':390,'height':844})
    guest=browser.new_page()
    for page in (admin,buyer,guest): page.set_default_timeout(20000)
    guest.goto(BASE+'/profile')
    expect(guest.get_by_role('heading',name='С возвращением')).to_be_visible()
    guest.goto(BASE+'/reg')
    guest.get_by_label('Электронная почта').fill('release-other@example.test')
    guest.get_by_label('Пароль',exact=True).fill(PASSWORD)
    guest.get_by_label('Повторите пароль').fill(PASSWORD)
    guest.get_by_role('checkbox').check()
    guest.get_by_role('button',name='Создать аккаунт →').click()
    expect(guest.get_by_role('heading',name='Личный кабинет')).to_be_visible()
    assert guest.request.get(BASE+'/api/manage/me/').status==403
    print('PASS registration, guest redirect, customer role')

    login(admin,ADMIN)
    admin.goto(BASE+'/manage/catalogs')
    expect(admin.get_by_role('heading',name='Каталоги',exact=True)).to_be_visible()
    catalogs=admin.request.get(BASE+'/api/catalog/').json()
    assert {x['code'] for x in catalogs}=={'cards','accessories'}
    catalog=next(x['id'] for x in catalogs if x['code']=='cards')
    product=mutate(admin,'POST','/api/manage/products/',{'name':'Release test deck','describe':'Release regression','catalog':catalog,'price':1000,'stock':3,'is_published':False},expected=201)
    pid=product['uuid']
    assert guest.request.get(BASE+'/api/catalog/products/'+pid+'/').status==404
    image=io.BytesIO()
    Image.new('RGB',(24,24),(120,100,80)).save(image,format='PNG')
    photo=mutate(admin,'POST','/api/manage/products/'+pid+'/images/',multipart={'image':{'name':'test.png','mimeType':'image/png','buffer':image.getvalue()}},expected=201)
    assert admin.request.get(BASE+photo['url']).status==200
    mutate(admin,'PATCH','/api/manage/products/'+pid+'/',{'is_published':True})
    mutate(admin,'PUT','/api/manage/orders/payment-settings/',{'details':'SYNTHETIC TEST DETAILS — DO NOT PAY'})
    print('PASS administrator, two catalogs, hidden product, upload, publish')

    login(buyer,BUYER)
    buyer.goto(BASE+'/product/'+pid)
    expect(buyer.get_by_role('heading',name='Release test deck')).to_be_visible()
    buyer.get_by_role('button',name=re.compile('Добавить в корзину')).click()
    drawer=buyer.get_by_role('dialog',name='Корзина')
    expect(drawer.get_by_label('Количество Release test deck')).to_have_text('1')
    drawer.get_by_role('link',name='Перейти в корзину').click()
    buyer.get_by_role('link',name='Оформить заказ').click()
    expect(buyer.get_by_role('heading',name='Оформление заказа')).to_be_visible()
    buyer.get_by_role('button',name='Почта России',exact=True).click()
    for k,v in {'fio':'Test Buyer','phone':'+79001234567','index':'614000','place':'Perm','street':'Test street','house':'1'}.items():
        buyer.locator('input[name='+k+']').fill(v)
    assert buyer.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    buyer.get_by_role('button',name='Отправить заявку').click()
    expect(buyer).to_have_url(re.compile('/order-success/'))
    oid=buyer.url.rsplit('/',1)[-1]
    order=status(buyer,oid,'pending')
    assert order['total']==1000 and order['payment_status']=='not_invoiced'
    assert guest.request.get(BASE+'/api/profile/orders/'+oid+'/').status==404
    assert buyer.request.get(BASE+'/api/catalog/products/'+pid+'/').json()['stock']==2
    assert not buyer.request.get(BASE+'/api/profile/cart/').json()['items']
    print('PASS mobile checkout, reservation, cart clear, owner isolation')

    path='/api/manage/orders/'+oid+'/'
    mutate(admin,'PATCH',path,{'status':'assembling'},expected=409)
    mutate(admin,'PATCH',path,{'status':'accepted','shipping_cost':350})
    invoice=status(buyer,oid,'accepted')
    assert invoice['amount_due']==1350 and 'SYNTHETIC TEST DETAILS' in invoice['payment_details']
    mutate(admin,'PATCH',path,{'status':'assembling'},expected=409)
    mutate(admin,'PATCH',path,{'payment_action':'paid'})
    mutate(admin,'PATCH',path,{'status':'assembling'})
    mutate(admin,'PATCH',path,{'status':'shipped','tracking_number':'12345678901234'})
    assert not status(buyer,oid,'shipped')['shipment']['can_refresh']
    buyer.goto(BASE+'/profile?tab=active')
    card=buyer.locator('article.profile-order-card').filter(has_text=order['number'])
    expect(card.get_by_text('Трек-номер: 12345678901234')).to_be_visible()
    expect(card.get_by_role('link',name='Отследить у перевозчика')).to_be_visible()
    expect(card.get_by_role('button',name='Проверить статус сейчас')).to_have_count(0)
    mutate(admin,'PATCH',path,{'status':'delivered'})
    buyer.goto(BASE+'/profile?tab=history')
    expect(buyer.locator('article.profile-order-card').filter(has_text=order['number']).locator('.profile-order-status')).to_have_text('Получен')
    assert buyer.request.get(BASE+'/api/catalog/products/'+pid+'/').json()['stock']==2
    print('PASS payment gate, manual delivery, tracking fallback, completed history')
    browser.close()
