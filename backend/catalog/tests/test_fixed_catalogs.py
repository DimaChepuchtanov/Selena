from django.db import IntegrityError, transaction
from django.test import TestCase
from django.db.models.deletion import ProtectedError
from uuid import uuid4

from catalog.models import Catalog, Product
from identity.models import User
from cart.models import CartItem


class FixedCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cards = Catalog.objects.get(code="cards")
        cls.acc = Catalog.objects.get(code="accessories")
        cls.admin = User.objects.create_user(
            login="fixed-catalog-admin@example.com",
            password="SyntheticTestOnly2026!",
            role=User.Role.ADMIN,
        )
        cls.buyer = User.objects.create_user(
            login="fixed-catalog-buyer@example.com", password="SyntheticTestOnly2026!"
        )
        cls.product = Product.objects.create(
            name="Card for moving",
            catalog=cls.cards,
            describe="Test",
            price=300,
            stock=4,
            is_published=True,
        )

    def test_public_codes_and_exact_categories(self):
        response = self.client.get("/api/catalog/")
        self.assertEqual(
            [(x["code"], x["name"]) for x in response.json()],
            [("cards", "Карточки"), ("accessories", "Аксессуары")],
        )
        self.assertEqual(self.client.get("/api/catalog/999999").status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/catalog/{self.cards.pk}").json()[0]["catalog_code"],
            "cards",
        )
        self.assertEqual(
            self.client.get(f"/api/catalog/products/{self.product.pk}/").json()[
                "catalog_code"
            ],
            "cards",
        )

    def test_database_rejects_unknown_duplicate_and_mismatched_codes(self):
        for code, name in [
            ("extra", "Extra"),
            ("cards", "Карточки"),
            ("accessories", "Other"),
        ]:
            with (
                self.subTest(code=code, name=name),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                Catalog.objects.create(code=code, name=name)

    def test_catalog_with_products_cannot_be_deleted_at_model_level(self):
        with self.assertRaises(ProtectedError):
            self.cards.delete()

    def test_empty_catalog_is_locked_in_admin(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.delete(f"/api/manage/catalogs/{self.acc.pk}/").status_code, 409
        )
        self.assertEqual(
            self.client.get("/api/manage/catalogs/").json()[0]["code"], "cards"
        )

    def test_move_product_preserves_cart_and_uuid(self):
        self.client.force_login(self.buyer)
        url = f"/api/profile/cart/items/{self.product.pk}/"
        self.assertEqual(
            self.client.post(
                url, {"quantity": 2}, content_type="application/json"
            ).status_code,
            200,
        )
        self.client.force_login(self.admin)
        result = self.client.patch(
            f"/api/manage/products/{self.product.pk}/",
            {"catalog": self.acc.pk, "price": 450},
            content_type="application/json",
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get(f"/api/catalog/{self.cards.pk}").json(), [])
        self.assertEqual(
            self.client.get(f"/api/catalog/{self.acc.pk}").json()[0]["uuid"],
            str(self.product.pk),
        )
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get("/api/profile/cart/").json()["total"], 900)
        item = CartItem.objects.select_related("product").get(cart__user=self.buyer)
        self.assertEqual(item.product, self.product)

    def test_missing_product_image_update_and_delete_return_404(self):
        self.client.force_login(self.admin)
        endpoint = f"/api/manage/products/{uuid4()}/images/123/"
        self.assertEqual(
            self.client.patch(
                endpoint, {"is_primary": True}, content_type="application/json"
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete(endpoint).status_code, 404)
