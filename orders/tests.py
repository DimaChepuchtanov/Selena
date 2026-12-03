from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from cart.models import CartItem
from catalog.models import ProductCard, ProductCatalog
from identity.models import Role
from orders.models import Order, OrderStatusHistory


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
        for target in ('accepted', 'assembling'):
            self.assertEqual(self.admin_client.patch(url, {'status': target}, content_type='application/json').status_code, 200)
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
        for target in ('accepted', 'assembling', 'shipped'):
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
