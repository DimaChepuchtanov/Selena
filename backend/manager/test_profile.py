"""Интеграционные проверки личного кабинета на стыке приложений."""

from uuid import uuid4

from django.conf import settings
from django.test import Client, TestCase
from django.urls import resolve, reverse

from catalog.models import ProductCard, ProductCatalog
from cart.models import CartItem
from delivery.models import DeliveryAddress
from identity.models import User
from orders.models import Order, OrderItem, OrderStatusHistory


class ProfileIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        """Готовит товары и заказы покупателей для проверки раздельного доступа."""
        cls.user = User.objects.create_user(
            login="profile-one@example.com", password="test-only-pass"
        )
        cls.other = User.objects.create_user(
            login="profile-two@example.com", password="test-only-pass"
        )
        cls.admin = User.objects.create_user(
            login="profile-admin@example.com",
            password="test-only-pass",
            role=User.Role.ADMIN,
        )
        cls.catalog = ProductCatalog.objects.get(code="cards")
        cls.product = ProductCard.objects.create(
            name="Test deck",
            describe="Description",
            price=1000,
            stock=5,
            catalog=cls.catalog,
            is_published=True,
        )
        cls.order = Order.objects.create(
            number="T-001",
            user=cls.user,
            total=2000,
            status="accepted",
            delivery_snapshot={"fio": "Old recipient", "city": "Perm"},
        )
        OrderItem.objects.create(
            order=cls.order,
            product=cls.product,
            product_name="Original deck",
            unit_price=1000,
            quantity=2,
        )
        cls.closed = Order.objects.create(
            number="T-002", user=cls.user, status="delivered", total=1000
        )
        cls.foreign = Order.objects.create(
            number="T-003", user=cls.other, status="accepted", total=1000
        )

    def setUp(self):
        """Начинает сессию покупателя и собирает адреса тестовых ресурсов."""
        self.client.force_login(self.user)
        self.cart = "/api/profile/cart/"
        self.item = self.cart + f"items/{self.product.pk}/"
        self.delivery = "/api/profile/delivery/"
        self.orders = "/api/profile/orders/"
        self.admin_url = f"/api/manage/orders/{self.order.pk}/"

    def json(self, method, url, payload):
        """Отправляет запрос с JSON-телом от имени текущего пользователя."""
        return getattr(self.client, method)(
            url, payload, content_type="application/json"
        )

    def test_profile_redirect_uses_session(self):
        """Проверяет переход в React для гостя и авторизованного покупателя."""
        origin = settings.FRONTEND_ORIGIN.rstrip("/")
        self.assertRedirects(
            Client().get("/profile/"),
            origin + "/auth?next=%2Fprofile",
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get("/profile/"),
            origin + "/profile",
            fetch_redirect_response=False,
        )

    def test_profile_route_contract(self):
        """Сверяет адреса React и именованные маршруты прикладных модулей."""
        order = self.order.pk
        product = self.product.pk
        routes = [
            ("cart:collection", "cart/", {}),
            ("cart:merge", "cart/merge/", {}),
            ("cart:item", f"cart/items/{product}/", {"product_uuid": product}),
            ("delivery:collection", "delivery/", {}),
            ("delivery:cities", "delivery/cities/", {}),
            ("delivery:points", "delivery/points/", {}),
            ("delivery:estimate", "delivery/estimate/", {}),
            ("delivery:item", "delivery/cdek/", {"service": "cdek"}),
            ("orders:collection", "orders/", {}),
            ("orders:checkout", "orders/checkout/", {}),
            ("orders:detail", f"orders/{order}/", {"order_uuid": order}),
            ("orders:cancel", f"orders/{order}/cancel/", {"order_uuid": order}),
            ("orders:tracking", f"orders/{order}/tracking/", {"order_uuid": order}),
            ("notifications:links", "messengers/", {}),
            (
                "notifications:link-action",
                "messengers/telegram/",
                {"provider": "telegram"},
            ),
        ]
        for name, suffix, kwargs in routes:
            with self.subTest(name=name):
                url = "/api/profile/" + suffix
                self.assertEqual(reverse(name, kwargs=kwargs), url)
                self.assertEqual(resolve(url).view_name, name)

    def test_guest_access_and_csrf(self):
        """Проверяет ограничения гостевого доступа и CSRF при изменении корзины."""
        guest = Client()
        for url in [
            self.cart,
            self.delivery,
            self.orders,
            self.orders + f"{self.order.pk}/",
        ]:
            self.assertEqual(guest.get(url).status_code, 401)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(
            csrf.post(
                self.item, {"quantity": 1}, content_type="application/json"
            ).status_code,
            403,
        )
        token = csrf.get("/user/csrf/").json()["csrfToken"]
        self.assertEqual(
            csrf.post(
                self.item,
                {"quantity": 1},
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            ).status_code,
            200,
        )

    def test_cart_add_increment_replace_delete(self):
        """Проверяет добавление, изменение количества и удаление позиции."""
        self.assertEqual(self.client.get(self.cart).json()["count"], 0)
        self.assertEqual(
            self.json("post", self.item, {"quantity": 2}).json()["total"], 2000
        )
        self.assertEqual(
            self.json("post", self.item, {"quantity": 1}).json()["count"], 3
        )
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 1)
        self.assertEqual(
            self.json("put", self.item, {"quantity": 1}).json()["count"], 1
        )
        self.assertEqual(self.client.delete(self.item).json()["count"], 0)

    def test_cart_stock_validation_and_current_price(self):
        """Сверяет количество и сумму корзины с текущими остатками и ценами."""
        for invalid in [0, -1, True, 1.5, "2", 10001]:
            self.assertEqual(
                self.json("post", self.item, {"quantity": invalid}).status_code, 400
            )
        self.assertEqual(self.json("post", self.item, {"quantity": 5}).status_code, 200)
        self.assertEqual(self.json("post", self.item, {"quantity": 1}).status_code, 409)
        ProductCard.objects.filter(pk=self.product.pk).update(price=1500, stock=4)
        data = self.client.get(self.cart).json()
        self.assertEqual(data["items"][0]["price"], 1500)
        self.assertFalse(data["items"][0]["available"])
        self.assertEqual(data["total"], 0)
        self.assertEqual(
            self.json("put", self.item, {"quantity": 4}).json()["total"], 6000
        )

    def test_hidden_and_deleted_catalog_product(self):
        """Проверяет сохранность истории заказа после удаления товара."""
        self.json("post", self.item, {"quantity": 1})
        ProductCard.objects.filter(pk=self.product.pk).update(is_published=False)
        row = self.client.get(self.cart).json()["items"][0]
        self.assertFalse(row["available"])
        self.assertEqual(row["price"], 0)
        self.assertEqual(self.json("post", self.item, {"quantity": 1}).status_code, 409)
        self.product.delete()
        self.assertEqual(self.client.get(self.cart).json()["count"], 0)
        self.assertEqual(
            self.client.get(self.orders + f"{self.order.pk}/").json()["items"][0][
                "name"
            ],
            "Original deck",
        )

    def test_cart_isolation_and_stale_account(self):
        """Исключает смешивание корзин при смене аккаунта."""
        self.json("post", self.item, {"quantity": 3})
        other = Client()
        other.force_login(self.other)
        self.assertEqual(other.get(self.cart).json()["count"], 0)
        self.assertEqual(
            other.post(
                self.item,
                {"quantity": 1},
                content_type="application/json",
                HTTP_X_SELENA_ACCOUNT=str(self.user.pk),
            ).status_code,
            401,
        )
        self.assertEqual(
            other.post(
                self.item, {"quantity": 1}, content_type="application/json"
            ).json()["count"],
            1,
        )
        self.assertEqual(self.client.get(self.cart).json()["count"], 3)
        self.client.logout()
        self.assertEqual(self.client.get(self.cart).status_code, 401)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.cart).json()["count"], 3)

    def test_merge_idempotent_stock_and_account_binding(self):
        """Проверяет повторное слияние корзины и привязку операции к аккаунту."""
        self.json("post", self.item, {"quantity": 2})
        payload = {
            "token": str(uuid4()),
            "items": [{"id": str(self.product.pk), "quantity": 5}],
        }
        first = self.json("post", self.cart + "merge/", payload).json()
        self.assertEqual(first["count"], 5)
        self.assertEqual(first["adjusted"], [str(self.product.pk)])
        self.assertEqual(
            self.json("post", self.cart + "merge/", payload).json()["count"], 5
        )
        self.client.force_login(self.other)
        self.assertEqual(
            self.json("post", self.cart + "merge/", payload).status_code, 409
        )
        self.assertEqual(self.client.get(self.cart).json()["count"], 0)

    def test_merge_invalid_payload_is_atomic(self):
        """Проверяет откат слияния при наличии некорректной позиции."""
        payload = {
            "token": str(uuid4()),
            "items": [
                {"id": str(self.product.pk), "quantity": 2},
                {"id": "bad", "quantity": 1},
            ],
        }
        self.assertEqual(
            self.json("post", self.cart + "merge/", payload).status_code, 400
        )
        self.assertEqual(self.client.get(self.cart).json()["count"], 0)

    def test_delivery_persist_separate_services_and_snapshot(self):
        """Проверяет раздельное хранение адресов и неизменность оформленного заказа."""
        cdek = {
            "fio": "New recipient",
            "phone": "+7 900 123-45-67",
            "city": "Perm",
            "mode": "point",
            "delivery_point": "PER1",
        }
        post = {
            "fio": "New recipient",
            "phone": "+79001234567",
            "index": "614000",
            "place": "Perm",
            "street": "Main",
            "house": "1",
        }
        self.assertEqual(
            self.json("put", self.delivery + "cdek/", cdek).status_code, 200
        )
        self.assertEqual(
            self.json("put", self.delivery + "russian_post/", post).status_code, 200
        )
        self.assertEqual(
            set(self.client.get(self.delivery).json()), {"cdek", "russian_post"}
        )
        cdek.update(mode="courier", address="Main 1")
        self.assertNotIn(
            "delivery_point", self.json("put", self.delivery + "cdek/", cdek).json()
        )
        self.assertEqual(DeliveryAddress.objects.filter(user=self.user).count(), 2)
        self.assertEqual(
            self.client.get(self.orders + f"{self.order.pk}/").json()["delivery"][
                "fio"
            ],
            "Old recipient",
        )
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.delivery).json(), {})

    def test_delivery_invalid_data(self):
        """Проверяет отказ в сохранении ошибочных данных доставки."""
        for data in [
            {},
            {
                "fio": "Name",
                "phone": "bad",
                "city": "Perm",
                "mode": "point",
                "delivery_point": "P1",
            },
            {"fio": "Name", "phone": "+79001234567", "city": "Perm", "mode": "courier"},
            {"user": str(self.other.pk)},
        ]:
            self.assertEqual(
                self.json("put", self.delivery + "cdek/", data).status_code, 400
            )
        self.assertEqual(
            self.json("put", self.delivery + "unknown/", {}).status_code, 400
        )
        self.assertFalse(DeliveryAddress.objects.exists())

    def test_orders_partition_and_idor(self):
        """Проверяет разделение истории, активных заказов и данных других клиентов."""
        self.assertEqual(
            [
                x["number"]
                for x in self.client.get(self.orders + "?scope=active").json()[
                    "results"
                ]
            ],
            ["T-001"],
        )
        self.assertEqual(
            [
                x["number"]
                for x in self.client.get(self.orders + "?scope=history").json()[
                    "results"
                ]
            ],
            ["T-002"],
        )
        self.assertEqual(
            self.client.get(self.orders + f"{self.foreign.pk}/").status_code, 404
        )
        self.assertEqual(
            self.client.patch(
                self.orders + f"{self.order.pk}/",
                {"status": "delivered"},
                content_type="application/json",
            ).status_code,
            405,
        )
        self.assertEqual(self.client.get("/api/manage/orders/").status_code, 403)

    def test_admin_transitions_and_history(self):
        """Сверяет переходы статусов администратора с историей заказа покупателя."""
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/api/manage/orders/").status_code, 200)
        self.assertEqual(
            self.json("patch", self.admin_url, {"status": "delivered"}).status_code, 409
        )
        for stage in ["assembling", "shipped", "delivered"]:
            self.assertEqual(
                self.json("patch", self.admin_url, {"status": stage}).status_code, 200
            )
        self.assertEqual(OrderStatusHistory.objects.filter(order=self.order).count(), 3)
        self.assertEqual(
            self.json("patch", self.admin_url, {"status": "accepted"}).status_code, 409
        )
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.get(self.orders + "?scope=active").json()["results"], []
        )
        self.assertEqual(
            len(self.client.get(self.orders + "?scope=history").json()["results"]), 2
        )
        self.assertEqual(
            len(self.client.get(self.orders + f"{self.order.pk}/").json()["history"]), 3
        )
