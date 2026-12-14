from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from cart.models import CartItem
from catalog.models import ProductCard, ProductCatalog
from identity.models import Role
from orders.models import Order, OrderStatusHistory, MessengerLink, SellerPayment, BotMessage, LinkChallenge
from django.utils import timezone
from datetime import timedelta
from unittest.mock import patch
from orders.api import expire_due
from notifications.service import dispatch_one


ORDERS = '/api/profile/orders/'
CART = '/api/profile/cart/'
DELIVERY = {'fio': 'Test Buyer', 'phone': '+79001234567', 'city': 'Perm',
            'mode': 'point', 'delivery_point': 'PER1'}


def add(client, product, quantity=1):
    return client.post(CART + f'items/{product.pk}/', {'quantity': quantity}, content_type='application/json')


def payload(client, **overrides):
    quote = client.get(ORDERS + 'checkout/').json()['quote']
    return {'token': str(uuid4()), 'quote': quote, 'service': 'cdek',
            'delivery': dict(DELIVERY), 'comment': 'Test comment', **overrides}


def submit(client, data):
    return client.post(ORDERS, data, content_type='application/json')


def cancel(client, order):
    return client.post(ORDERS + f'{order.pk}/cancel/', {}, content_type='application/json')


@override_settings(ORDER_CHECKOUT_ENABLED=True)
class CheckoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.user = users.create_user(login='checkout@example.com', password='test-only-pass')
        cls.other = users.create_user(login='checkout-other@example.com', password='test-only-pass')
        cls.admin = users.create_user(login='checkout-admin@example.com', password='test-only-pass',
                                      role=Role.objects.get(role=Role.RoleChoices.ADMIN))
        MessengerLink.objects.create(user=cls.user, provider='telegram', external_id='101')
        MessengerLink.objects.create(user=cls.other, provider='vk', external_id='102')
        SellerPayment.objects.create(pk=1, details='Test seller account')
        cls.product = ProductCard.objects.create(name='Checkout deck', describe='', price=1000, stock=5,
                                                 catalog=ProductCatalog.objects.get(code='cards'), is_published=True)
        cls.extra = ProductCard.objects.create(name='Checkout pouch', describe='', price=200, stock=5,
                                               catalog=ProductCatalog.objects.get(code='accessories'), is_published=True)

    def setUp(self):
        self.client.force_login(self.user)
        self.admin_client = Client()
        self.admin_client.force_login(self.admin)

    def make_order(self):
        self.assertEqual(add(self.client, self.product, 2).status_code, 200)
        response = submit(self.client, payload(self.client))
        self.assertEqual(response.status_code, 201, response.content)
        return Order.objects.get(pk=response.json()['uuid'])

    def test_checkout_selection_snapshot_idempotency_and_isolation(self):
        self.assertEqual(add(self.client, self.product, 2).status_code, 200)
        self.assertEqual(add(self.client, self.extra).status_code, 200)
        self.client.patch(CART, {'ids': [str(self.extra.pk)], 'selected': False}, content_type='application/json')
        data = payload(self.client)
        preview = self.client.get(ORDERS + 'checkout/').json()
        self.assertEqual(preview['total'], 2000)
        response = submit(self.client, data)
        self.assertEqual(response.status_code, 201, response.content)
        order = Order.objects.get(pk=response.json()['uuid'])
        self.assertEqual(order.total, 2000)
        self.assertTrue(order.stock_reserved)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)
        self.assertEqual(list(CartItem.objects.filter(cart__user=self.user).values_list('product_id', flat=True)), [self.extra.pk])
        self.assertEqual(submit(self.client, data).json()['uuid'], str(order.pk))
        self.assertEqual(submit(self.client, {**data, 'comment': 'different'}).status_code, 409)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderStatusHistory.objects.filter(order=order).count(), 1)
        ProductCard.objects.filter(pk=self.product.pk).update(name='Changed', price=9999)
        self.client.put('/api/profile/delivery/cdek/', {**DELIVERY, 'fio': 'New Buyer'}, content_type='application/json')
        detail = self.client.get(ORDERS + f'{order.pk}/').json()
        self.assertEqual(detail['items'][0]['name'], 'Checkout deck')
        self.assertEqual(detail['items'][0]['price'], 1000)
        self.assertEqual(detail['delivery']['fio'], 'Test Buyer')
        self.assertEqual(detail['comment'], 'Test comment')
        other = Client()
        other.force_login(self.other)
        self.assertEqual(other.get(ORDERS + f'{order.pk}/').status_code, 404)
        self.assertEqual(cancel(other, order).status_code, 404)

    def test_price_stock_selection_and_tampered_quote_rejected(self):
        add(self.client, self.product, 2)
        data = payload(self.client)
        ProductCard.objects.filter(pk=self.product.pk).update(price=1200)
        self.assertEqual(submit(self.client, data).status_code, 409)
        data = payload(self.client)
        ProductCard.objects.filter(pk=self.product.pk).update(stock=1)
        self.assertEqual(submit(self.client, data).status_code, 409)
        ProductCard.objects.filter(pk=self.product.pk).update(stock=5)
        data = payload(self.client)
        self.assertEqual(submit(self.client, {**data, 'quote': 'forged'}).status_code, 409)
        self.client.patch(CART, {'ids': [str(self.product.pk)], 'selected': False}, content_type='application/json')
        self.assertEqual(submit(self.client, data).status_code, 409)
        self.assertFalse(Order.objects.exists())
        self.assertEqual(CartItem.objects.get(cart__user=self.user).quantity, 2)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_unavailable_positions_remain_and_valid_delivery_required(self):
        add(self.client, self.product)
        add(self.client, self.extra)
        ProductCard.objects.filter(pk=self.extra.pk).update(stock=0)
        data = payload(self.client)
        self.assertEqual(submit(self.client, {**data, 'delivery': {}}).status_code, 400)
        self.assertEqual(submit(self.client, {**data, 'total': 1}).status_code, 400)
        self.assertEqual(submit(self.client, data).status_code, 201)
        self.assertEqual(CartItem.objects.get(cart__user=self.user).product_id, self.extra.pk)

    def test_customer_cancel_once_and_legacy_order_no_stock_credit(self):
        order = self.make_order()
        for _ in range(2):
            self.assertEqual(cancel(self.client, order).status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)
        self.assertEqual(OrderStatusHistory.objects.filter(order=order, status='cancelled').count(), 1)
        order.refresh_from_db()
        self.assertFalse(order.stock_reserved)
        legacy = Order.objects.create(number='LEGACY-ORDER', user=self.user, status='accepted')
        self.assertEqual(cancel(self.client, legacy).status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_admin_cancel_during_assembly_and_delete_protection(self):
        order = self.make_order()
        url = f'/api/manage/orders/{order.pk}/'
        product_url = f'/api/manage/products/{self.product.pk}/'
        self.assertEqual(self.admin_client.delete(product_url).status_code, 409)
        self.assertEqual(self.admin_client.patch(url, {'status': 'accepted', 'shipping_cost': 350}, content_type='application/json').status_code, 200)
        self.assertEqual(self.admin_client.patch(url, {'status': 'assembling'}, content_type='application/json').status_code, 409)
        self.assertEqual(self.admin_client.patch(url, {'payment_action': 'paid'}, content_type='application/json').status_code, 200)
        self.assertEqual(self.admin_client.patch(url, {'status': 'assembling'}, content_type='application/json').status_code, 200)
        self.assertEqual(cancel(self.client, order).status_code, 409)
        for _ in range(2):
            self.assertEqual(self.admin_client.patch(url, {'status': 'cancelled'}, content_type='application/json').status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)
        self.assertEqual(self.admin_client.delete(product_url).status_code, 204)
        self.assertEqual(self.client.get(ORDERS + f'{order.pk}/').json()['items'][0]['name'], 'Checkout deck')

    def test_shipped_cannot_cancel_and_admin_search(self):
        order = self.make_order()
        url = f'/api/manage/orders/{order.pk}/'
        self.assertEqual(self.admin_client.patch(url, {'status': 'accepted', 'shipping_cost': 0}, content_type='application/json').status_code, 200)
        self.assertEqual(self.admin_client.patch(url, {'payment_action': 'paid'}, content_type='application/json').status_code, 200)
        for target in ('assembling', 'shipped'):
            self.assertEqual(self.admin_client.patch(url, {'status': target}, content_type='application/json').status_code, 200)
        self.assertEqual(cancel(self.client, order).status_code, 409)
        self.assertEqual(self.admin_client.patch(url, {'status': 'cancelled'}, content_type='application/json').status_code, 409)
        self.assertEqual(self.admin_client.get('/api/manage/orders/', {'status': 'shipped', 'q': order.number}).json()['results'][0]['uuid'], str(order.pk))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

    def test_auth_csrf_and_production_gate(self):
        self.assertEqual(Client().get(ORDERS+'checkout/').status_code, 401)
        self.assertEqual(Client().post(ORDERS, {}, content_type='application/json').status_code, 401)
        add(self.client, self.product)
        data = payload(self.client)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(submit(csrf, data).status_code, 403)
        with self.settings(ORDER_CHECKOUT_ENABLED=False):
            self.assertFalse(self.client.get(ORDERS+'checkout/').json()['enabled'])
            self.assertEqual(submit(self.client, data).status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_required_messenger_and_manual_invoice(self):
        add(self.client, self.product)
        data = payload(self.client)
        MessengerLink.objects.filter(user=self.user).update(active=False)
        self.assertFalse(self.client.get(ORDERS+'checkout/').json()['messenger_ready'])
        self.assertEqual(submit(self.client, data).status_code, 409)
        MessengerLink.objects.filter(user=self.user).update(active=True)
        response = submit(self.client, data)
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.json()['uuid'])
        self.assertEqual(order.payment_status, 'not_invoiced')
        self.assertNotIn('payment_details', response.json())
        self.assertEqual(BotMessage.objects.filter(order=order).count(), 1)
        self.assertNotIn('Test seller account', BotMessage.objects.get(order=order).text)
        url = f'/api/manage/orders/{order.pk}/'
        self.assertEqual(self.admin_client.patch(url, {'status':'accepted'}, content_type='application/json').status_code, 400)
        self.assertEqual(self.admin_client.patch(url, {'status':'accepted','shipping_cost':350}, content_type='application/json').status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'awaiting')
        self.assertEqual(order.shipping_cost, 350)
        self.assertTrue(BotMessage.objects.filter(order=order,text__contains='Test seller account').exists())
        self.assertEqual(self.client.get(ORDERS+f'{order.pk}/').json()['amount_due'], 1350)
        self.assertEqual(self.admin_client.patch(url, {'payment_action':'paid'}, content_type='application/json').status_code, 200)
        self.assertEqual(cancel(self.client, order).json()['payment_status'], 'refund_pending')
        self.assertEqual(self.admin_client.patch(url, {'payment_action':'refunded'}, content_type='application/json').json()['payment_status'], 'refunded')

    def test_expiry_releases_once_and_paid_reservation_survives(self):
        order = self.make_order()
        self.assertTrue(timezone.now()+timedelta(hours=23, minutes=59)<order.reserve_until<=timezone.now()+timedelta(hours=24))
        Order.objects.filter(pk=order.pk).update(reserve_until=timezone.now()-timedelta(seconds=1))
        self.assertEqual(expire_due(), 1)
        self.assertEqual(expire_due(), 0)
        order.refresh_from_db()
        self.assertEqual(order.status,'cancelled')
        self.assertEqual(order.payment_status,'void')
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock,5)
        paid = self.make_order()
        url = f'/api/manage/orders/{paid.pk}/'
        self.assertEqual(self.admin_client.patch(url, {'status':'accepted','shipping_cost':0}, content_type='application/json').status_code,200)
        self.assertEqual(self.admin_client.patch(url, {'payment_action':'paid'}, content_type='application/json').status_code,200)
        Order.objects.filter(pk=paid.pk).update(reserve_until=timezone.now()-timedelta(seconds=1))
        self.assertEqual(expire_due(),0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock,3)

    def test_other_account_cannot_use_quote(self):
        add(self.client, self.product)
        data = payload(self.client)
        other = Client()
        other.force_login(self.other)
        add(other, self.product)
        self.assertEqual(submit(other, data).status_code, 409)
        self.assertFalse(Order.objects.exists())


@override_settings(ORDER_CHECKOUT_ENABLED=True)
class ConcurrentCheckoutTests(TransactionTestCase):
    def setUp(self):
        role, _ = Role.objects.get_or_create(role=Role.RoleChoices.USER)
        catalog, _ = ProductCatalog.objects.get_or_create(code='cards', defaults={'name': 'Карточки'})
        self.product = ProductCard.objects.create(name='Last deck', describe='', price=100, stock=1,
                                                   catalog=catalog, is_published=True)
        self.clients = []
        for index in range(2):
            user = get_user_model().objects.create_user(login=f'race{index}@example.com',
                                                        password='test-only-pass', role=role)
            MessengerLink.objects.create(user=user, provider='telegram', external_id=str(1000+index))
            client = Client()
            client.force_login(user)
            self.assertEqual(add(client, self.product).status_code, 200)
            self.clients.append(client)

    def test_two_buyers_cannot_reserve_last_item(self):
        barrier = Barrier(2)
        requests = [(client, payload(client)) for client in self.clients]

        def worker(pair):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return submit(*pair).status_code
            finally:
                # Production CONN_MAX_AGE keeps healthy connections alive; close explicitly.
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(worker, requests))
        self.assertEqual(sorted(outcomes), [201, 409])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 0)
        self.assertEqual(Order.objects.count(), 1)

@override_settings(TELEGRAM_UPDATE_MODE='webhook', TELEGRAM_BOT_TOKEN='test-token', TELEGRAM_BOT_USERNAME='test_bot',
                   TELEGRAM_WEBHOOK_SECRET='test-secret', VK_BOT_TOKEN='test-token',
                   VK_GROUP_ID='123', VK_CALLBACK_SECRET='test-secret', VK_CALLBACK_CONFIRMATION='test-confirm')
class MessengerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.user = users.create_user(login='bot-one@example.com', password='test-only-pass')
        cls.other = users.create_user(login='bot-two@example.com', password='test-only-pass')
        cls.admin = users.create_user(login='bot-admin@example.com', password='test-only-pass',
                                      role=Role.objects.get(role=Role.RoleChoices.ADMIN))

    def setUp(self):
        self.client.force_login(self.user)

    def telegram(self, text, event=1, uid=1001, secret='test-secret'):
        return Client().post('/api/bots/telegram/', {'update_id':event,'message':{
            'from':{'id':uid},'chat':{'id':uid,'type':'private'},'text':text}},
            content_type='application/json', HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret)

    def vk(self, text, event='event-1', uid=2001):
        return Client().post('/api/bots/vk/', {'type':'message_new','group_id':123,'secret':'test-secret',
            'event_id':event,'object':{'message':{'from_id':uid,'peer_id':uid,'text':text}}},
            content_type='application/json')

    def connect(self, provider):
        url = '/api/profile/messengers/'+provider+'/'
        result = self.client.post(url, {'action':'start'}, content_type='application/json')
        self.assertEqual(result.status_code, 200)
        token = result.json()['token']
        hook = self.telegram if provider=='telegram' else self.vk
        self.assertEqual(hook('/link '+token).status_code, 200)
        message = BotMessage.objects.get(secret=True,provider=provider)
        code = message.text.split(': ')[1].split('.')[0]
        self.assertFalse(MessengerLink.objects.filter(user=self.user).exists())
        response = self.client.post(url, {'action':'verify','token':token,'code':code}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.client.post(url, {'action':'verify','token':token,'code':code}, content_type='application/json').status_code,409)
        self.assertFalse(LinkChallenge.objects.exists())

    def test_telegram_binding_duplicate_callback_and_chat(self):
        self.assertEqual(self.telegram('/start',secret='wrong').status_code,403)
        self.connect('telegram')
        self.assertEqual(self.telegram('/support Test chat',event=2).status_code,200)
        self.assertEqual(self.telegram('/support Test chat',event=2).status_code,200)
        self.assertEqual(BotMessage.objects.filter(direction='in').count(),1)
        link = MessengerLink.objects.get(user=self.user)
        url = f'/api/manage/orders/conversations/{link.pk}/'
        self.assertEqual(self.client.get(url).status_code,403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url,{'text':'Reply'},content_type='application/json').status_code,200)
        rows = self.client.get(url).json()['results']
        self.assertTrue(any(x['text']=='Test chat' for x in rows))
        self.assertTrue(any(x['text']=='Reply' for x in rows))

    def test_vk_binding_and_owned_status(self):
        self.connect('vk')
        Order.objects.create(user=self.other,number='OTHER-ORDER')
        self.assertEqual(self.vk('/status OTHER-ORDER',event='event-2').status_code,200)
        self.assertEqual(BotMessage.objects.latest('pk').text,'Заказ не найден. Используйте /orders.')
        self.assertEqual(Client().post('/api/bots/vk/',{'type':'confirmation','group_id':123,'secret':'test-secret'},content_type='application/json').content,b'test-confirm')

    def test_worker_retry_and_skip_unlinked(self):
        link = MessengerLink.objects.create(user=self.user,provider='telegram',external_id='123')
        row = BotMessage.objects.create(link=link,provider='telegram',external_id='123',text='Test',next_attempt=timezone.now())
        with patch('notifications.service.transport', side_effect=RuntimeError('temporary')) as transport:
            self.assertTrue(dispatch_one())
            transport.assert_called_once()
        row.refresh_from_db()
        self.assertEqual(row.state,'queued')
        self.assertEqual(row.attempts,1)
        BotMessage.objects.filter(pk=row.pk).update(next_attempt=timezone.now())
        MessengerLink.objects.filter(pk=link.pk).update(active=False)
        with patch('notifications.service.transport') as transport:
            self.assertTrue(dispatch_one())
            transport.assert_not_called()
        row.refresh_from_db()
        self.assertEqual(row.state,'skipped')

    def test_challenge_cannot_be_confirmed_by_another_account(self):
        url='/api/profile/messengers/telegram/'
        token=self.client.post(url,{'action':'start'},content_type='application/json').json()['token']
        self.telegram('/link '+token)
        code=BotMessage.objects.get(secret=True).text.split(': ')[1].split('.')[0]
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url,{'action':'verify','token':token,'code':code},content_type='application/json').status_code,409)
        self.assertFalse(MessengerLink.objects.exists())

    def test_status_and_payment_command_only_for_owner_and_current_invoice(self):
        link = MessengerLink.objects.create(user=self.user,provider='telegram',external_id='1001')
        order = Order.objects.create(user=self.user,number='OWN-ORDER',status='accepted',total=1000,
                                     shipping_cost=350,payment_status='awaiting',payment_details='Test bank details',
                                     reserve_until=timezone.now()+timedelta(hours=1))
        self.assertEqual(self.telegram('/orders',event=10).status_code,200)
        self.assertIn('OWN-ORDER',BotMessage.objects.latest('pk').text)
        self.assertEqual(self.telegram('/status OWN-ORDER',event=11).status_code,200)
        self.assertIn('1 350 ₽',BotMessage.objects.latest('pk').text)
        self.assertEqual(self.telegram('/payment OWN-ORDER',event=12).status_code,200)
        invoice=BotMessage.objects.latest('pk')
        self.assertIn('Test bank details',invoice.text)
        self.assertEqual(invoice.order_id,order.pk)
        BotMessage.objects.exclude(pk=invoice.pk).update(state='sent')
        Order.objects.filter(pk=order.pk).update(payment_status='paid')
        with patch('notifications.service.transport') as transport:
            self.assertTrue(dispatch_one())
            transport.assert_not_called()
        invoice.refresh_from_db()
        self.assertEqual(invoice.state,'skipped')
        self.assertEqual(self.telegram('/payment OWN-ORDER',event=13).status_code,200)
        self.assertNotIn('Test bank details',BotMessage.objects.latest('pk').text)

    def test_synthetic_browser_identity_is_never_sent(self):
        link=MessengerLink.objects.create(user=self.user,provider='telegram',external_id='synthetic-browser')
        row=BotMessage.objects.create(link=link,provider='telegram',external_id=link.external_id,text='Test',next_attempt=timezone.now())
        with patch('notifications.service.transport') as transport:
            self.assertTrue(dispatch_one())
            transport.assert_not_called()
        row.refresh_from_db()
        self.assertEqual(row.state,'skipped')

    @override_settings(TELEGRAM_UPDATE_MODE='polling', TELEGRAM_WEBHOOK_SECRET='')
    def test_local_polling_links_and_deduplicates_without_webhook(self):
        from notifications.service import TelegramPoller
        url = '/api/profile/messengers/telegram/'
        token = self.client.post(url, {'action':'start'}, content_type='application/json').json()['token']
        update = {'update_id':50,'message':{'from':{'id':1001},'chat':{'id':1001,'type':'private'},'text':'/start '+token}}
        poller = TelegramPoller()
        with patch('notifications.service.telegram_call', return_value=[update]) as call:
            self.assertEqual(poller.poll(),1)
            self.assertEqual(poller.poll(),1)
            self.assertEqual(call.call_args.args[1]['offset'],51)
        self.assertEqual(BotMessage.objects.filter(secret=True).count(),1)
        code = BotMessage.objects.get(secret=True).text.split(': ')[1].split('.')[0]
        self.assertEqual(self.client.post(url, {'action':'verify','token':token,'code':code},content_type='application/json').status_code,200)
        self.assertEqual(self.telegram('/orders',event=51).status_code,403)

    @override_settings(TELEGRAM_UPDATE_MODE='polling')
    def test_polling_failure_does_not_advance_offset(self):
        from notifications.service import TelegramPoller
        poller = TelegramPoller()
        with patch('notifications.service.telegram_call', return_value=[{'update_id':50}]):
            poller.poll()
        with patch('notifications.service.telegram_call', return_value=[{'update_id':51}]), patch('notifications.service.process_telegram_update', side_effect=RuntimeError('database failure')):
            with self.assertRaises(RuntimeError):
                poller.poll()
        self.assertEqual(poller.offset,51)

    def test_bot_order_buttons_owner_and_callback_dedupe(self):
        MessengerLink.objects.create(user=self.user,provider='telegram',external_id='1001')
        own=Order.objects.create(user=self.user,number='OWN-BUTTON',status='assembling',total=6960,payment_status='paid')
        other=Order.objects.create(user=self.other,number='OTHER-BUTTON',total=9999)
        self.telegram('/orders',event=100)
        listed=BotMessage.objects.latest('pk')
        self.assertIn('OWN-BUTTON',listed.text)
        self.assertNotIn('OTHER-BUTTON',listed.text)
        self.assertEqual(listed.buttons[0][0]['action'],'detail:'+own.pk.hex)
        def press(order,event,uid=1001):
            return Client().post('/api/bots/telegram/',{'update_id':event,'callback_query':{'id':'cb-'+str(event),'from':{'id':uid},'message':{'chat':{'id':uid,'type':'private'}},'data':'detail:'+order.pk.hex}},content_type='application/json',HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN='test-secret')
        self.assertEqual(press(own,101).status_code,200)
        row=BotMessage.objects.latest('pk')
        self.assertIn('📦 Собираем заказ',row.text)
        self.assertIn('6 960 ₽',row.text)
        count=BotMessage.objects.count()
        press(own,101)
        self.assertEqual(BotMessage.objects.count(),count)
        press(other,102)
        self.assertEqual(BotMessage.objects.latest('pk').text,'Заказ не найден. Используйте /orders.')
        self.assertFalse(BotMessage.objects.filter(direction='in').exists())

    def test_vk_details_payload_and_transport(self):
        import json
        from notifications.service import transport
        MessengerLink.objects.create(user=self.user,provider='vk',external_id='2001')
        own=Order.objects.create(user=self.user,number='VK-OWN',status='shipped',total=500)
        self.vk('/orders',event='list')
        row=BotMessage.objects.latest('pk')
        self.assertEqual(row.buttons[0][0]['action'],'detail:'+own.pk.hex)
        data={'type':'message_new','group_id':123,'secret':'test-secret','event_id':'click','object':{'message':{'from_id':2001,'peer_id':2001,'text':'Подробнее','payload':json.dumps({'selena':'detail:'+own.pk.hex})}}}
        self.assertEqual(Client().post('/api/bots/vk/',data,content_type='application/json').status_code,200)
        self.assertIn('VK-OWN',BotMessage.objects.latest('pk').text)
        self.assertFalse(BotMessage.objects.filter(direction='in').exists())
        with patch('notifications.service.urlopen') as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value=b'{"response":1}'
            transport(row)
            from urllib.parse import parse_qs
            params=parse_qs(urlopen.call_args.args[0].data.decode())
            keyboard=json.loads(params['keyboard'][0])
            self.assertTrue(keyboard['inline'])
            self.assertEqual(json.loads(keyboard['buttons'][0][0]['action']['payload'])['selena'],'detail:'+own.pk.hex)

    def test_bot_commands_and_telegram_keyboard(self):
        from notifications.service import register_telegram_commands, transport
        from notifications import bot_ui
        with patch('notifications.service.telegram_call',return_value=True) as call:
            register_telegram_commands()
            self.assertEqual(call.call_args.args[0],'setMyCommands')
            self.assertIn('orders',[x['command'] for x in call.call_args.args[1]['commands']])
            row=BotMessage.objects.create(provider='telegram',external_id='1001',text='Menu',buttons=bot_ui.menu_buttons(),next_attempt=timezone.now())
            transport(row)
            self.assertEqual(call.call_args.args[1]['reply_markup']['inline_keyboard'][0][0]['callback_data'],'orders:0')

    def test_bot_lists_paginate_and_history(self):
        from notifications.bot_ui import list_orders
        for i in range(7):
            Order.objects.create(user=self.user,number='PAGE-'+str(i))
        Order.objects.create(user=self.user,number='HISTORY-1',status='delivered')
        text,rows=list_orders(self.user,'orders',0)
        self.assertEqual(len(rows),6)
        self.assertEqual(rows[-1][0]['action'],'orders:1')
        text,rows=list_orders(self.user,'orders',1)
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[-1][0]['action'],'orders:0')
        text,rows=list_orders(self.user,'history',0)
        self.assertIn('HISTORY-1',text)

    def test_notification_templates_do_not_expose_payment_details_early(self):
        from notifications.bot_ui import format_order
        order=Order.objects.create(user=self.user,number='TEMPLATE',total=6000,shipping_cost=960,payment_status='paid',tracking_number='1234567890',payment_details='Hidden details')
        for event in ('created','negotiating','paid','assembling','shipped','tracking','delivery','delivered','cancelled','refunded'):
            text=format_order(order,event=event)
            self.assertIn('6 960 ₽',text)
            self.assertNotIn('Hidden details',text)
            self.assertIn('\n\n',text)

    @override_settings(TELEGRAM_ENABLED=False,ORDER_CHECKOUT_ENABLED=True)
    def test_vk_only_checkout_and_disabled_telegram_outbox(self):
        from notifications.service import configured, discard_disabled_messages, notify_order
        self.assertFalse(configured('telegram'))
        self.assertTrue(configured('vk'))
        telegram=MessengerLink.objects.create(user=self.user,provider='telegram',external_id='1001')
        self.assertEqual([r['provider'] for r in self.client.get('/api/profile/messengers/').json()['results']],['vk'])
        self.assertEqual(self.telegram('/orders').status_code,404)
        product=ProductCard.objects.create(name='VK only deck',price=100,stock=2,describe='',catalog=ProductCatalog.objects.get(code='cards'),is_published=True)
        self.assertEqual(add(self.client,product).status_code,200)
        self.assertFalse(self.client.get(ORDERS+'checkout/').json()['messenger_ready'])
        self.assertEqual(submit(self.client,payload(self.client)).status_code,409)
        self.assertFalse(Order.objects.exists())
        old=BotMessage.objects.create(provider='telegram',external_id='1001',text='Old message',link=telegram,next_attempt=timezone.now())
        secret=BotMessage.objects.create(provider='telegram',external_id='1001',text='Old secret',secret=True,next_attempt=timezone.now())
        discard_disabled_messages()
        old.refresh_from_db()
        secret.refresh_from_db()
        self.assertEqual(old.state,'skipped')
        self.assertEqual(secret.state,'skipped')
        self.assertNotEqual(secret.text,'Old secret')
        MessengerLink.objects.create(user=self.user,provider='vk',external_id='2001')
        self.assertTrue(self.client.get(ORDERS+'checkout/').json()['messenger_ready'])
        response=submit(self.client,payload(self.client))
        self.assertEqual(response.status_code,201,response.content)
        order=Order.objects.get(pk=response.json()['uuid'])
        self.assertEqual(set(BotMessage.objects.filter(order=order).values_list('provider',flat=True)),{'vk'})
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(f'/api/manage/orders/conversations/{telegram.pk}/',{'text':'No Telegram'},content_type='application/json').status_code,409)
        self.assertTrue(MessengerLink.objects.filter(pk=telegram.pk,active=True).exists())
        with patch('notifications.service.transport') as transport:
            late=BotMessage.objects.create(provider='telegram',external_id='1001',text='Late old message',link=telegram,next_attempt=timezone.now())
            while dispatch_one():
                pass
            late.refresh_from_db()
            self.assertEqual(late.state,'skipped')
            self.assertTrue(all(call.args[0].provider=='vk' for call in transport.call_args_list))
