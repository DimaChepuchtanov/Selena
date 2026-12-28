from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from backend.cart.models import CartItem, CartMutation
from catalog.models import ProductCard, ProductCatalog


class CartFeatureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(login='cart-feature@example.com', password='Test-only-2026!')
        cls.other = get_user_model().objects.create_user(login='cart-other@example.com', password='Test-only-2026!')
        cls.p = ProductCard.objects.create(name='Cart card', describe='', price=100, stock=10,
                                          catalog=ProductCatalog.objects.get(code='cards'), is_published=True)
        cls.q = ProductCard.objects.create(name='Cart pouch', describe='', price=40, stock=8,
                                          catalog=ProductCatalog.objects.get(code='accessories'), is_published=True)

    def setUp(self):
        self.client.force_login(self.user)
        self.url = '/api/profile/cart/'
        self.item = self.url + f'items/{self.p.pk}/'
        self.second = self.url + f'items/{self.q.pk}/'

    def call(self, method, url, data):
        return getattr(self.client, method)(url, data, content_type='application/json')

    def add(self, url=None, quantity=1):
        return self.call('post', url or self.item, {'quantity': quantity})

    def test_selection_persistence_and_authoritative_totals(self):
        self.add(quantity=2)
        self.add(self.second, 3)
        response = self.call('patch', self.url, {'ids': [str(self.p.pk)], 'selected': False})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total'], 320)
        self.assertEqual(response.json()['selected_total'], 120)
        self.assertEqual(response.json()['selected_count'], 3)
        self.assertFalse(CartItem.objects.get(product=self.p).selected)
        self.assertEqual(self.client.get(self.url).json()['selected_total'], 120)
        self.call('patch', self.item, {'selected': True})
        self.assertEqual(self.client.get(self.url).json()['selected_total'], 320)

    def test_clear_is_atomic_idempotent_and_account_specific(self):
        self.add()
        other = Client()
        other.force_login(self.other)
        other.post(self.item, {'quantity': 2}, content_type='application/json')
        for _ in range(2):
            self.assertEqual(self.client.delete(self.url).json()['count'], 0)
        self.assertEqual(other.get(self.url).json()['count'], 2)
        self.assertEqual(Client().delete(self.url).status_code, 401)

    def test_repeated_add_and_delta_token(self):
        token = str(uuid4())
        for _ in range(2):
            self.assertEqual(self.call('post', self.item, {'quantity': 2, 'token': token}).json()['count'], 2)
        self.assertEqual(self.call('post', self.item, {'quantity': 3, 'token': token}).status_code, 409)
        payload = {'delta': 1, 'token': str(uuid4())}
        for _ in range(2):
            self.assertEqual(self.call('patch', self.item, payload).json()['count'], 3)
        self.assertEqual(CartMutation.objects.count(), 2)

    def test_delta_reduces_overstock_and_never_increments_past_stock(self):
        self.add(quantity=5)
        ProductCard.objects.filter(pk=self.p.pk).update(stock=2, price=150)
        self.assertEqual(self.call('patch', self.item, {'delta': 1}).status_code, 409)
        for expected in (4, 3, 2):
            result = self.call('patch', self.item, {'delta': -1}).json()
            self.assertEqual(result['count'], expected)
            self.assertEqual(result['selected_total'], 300 if expected == 2 else 0)
        self.assertEqual(self.call('patch', self.item, {'delta': True}).status_code, 400)

    def test_guest_quote_ignores_supplied_prices_and_hides_unpublished(self):
        guest = Client()
        endpoint = '/api/cart/quote/'
        ProductCard.objects.filter(pk=self.q.pk).update(is_published=False)
        data = {'items': [{'id': str(self.p.pk), 'quantity': 2, 'price': 1, 'selected': True},
                          {'id': str(self.q.pk), 'quantity': 1},
                          {'id': str(uuid4()), 'quantity': 1}]}
        result = guest.post(endpoint, data, content_type='application/json')
        self.assertEqual(result.status_code, 200)
        rows = result.json()['items']
        self.assertEqual(rows[0]['price'], 100)
        self.assertEqual(result.json()['selected_total'], 200)
        for row in rows[1:]:
            self.assertEqual(row['name'], 'Товар недоступен')
            self.assertFalse(row['available'])
            self.assertEqual(row['price'], 0)
        self.assertEqual(CartItem.objects.count(), 0)
        self.assertIn('no-store', result['Cache-Control'])

    def test_invalid_selection_and_quote_are_rejected(self):
        self.add()
        self.assertEqual(self.call('patch', self.url, {'ids': ['invalid'], 'selected': False}).status_code, 400)
        self.assertEqual(self.call('patch', self.item, {'selected': 'false'}).status_code, 400)
        self.assertEqual(self.call('patch', self.item, {'selected': False, 'delta': 1}).status_code, 400)
        self.assertEqual(self.call('post', '/api/cart/quote/', {'items': [{'id': str(self.p.pk), 'quantity': 0}]}).status_code, 400)
        self.assertEqual(self.call('post', '/api/cart/quote/', {'items': [{'id': str(self.p.pk), 'quantity': 1}]*2}).status_code, 400)
        self.assertTrue(CartItem.objects.get(product=self.p).selected)

    def test_merge_preserves_selection_and_existing_account_choice(self):
        self.add()
        self.call('patch', self.item, {'selected': False})
        response = self.call('post', self.url+'merge/', {'token': str(uuid4()), 'items': [
            {'id': str(self.p.pk), 'quantity': 1, 'selected': True},
            {'id': str(self.q.pk), 'quantity': 1, 'selected': False}]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 3)
        self.assertEqual(response.json()['selected_count'], 0)

    def test_quote_and_clear_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post('/api/cart/quote/', {'items': []}, content_type='application/json').status_code, 403)
        csrf = client.get('/user/csrf/').json()['csrfToken']
        self.assertEqual(client.post('/api/cart/quote/', {'items': []}, content_type='application/json', HTTP_X_CSRFTOKEN=csrf).status_code, 200)
        client.force_login(self.user)
        self.assertEqual(client.delete(self.url).status_code, 403)
