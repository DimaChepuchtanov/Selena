"""Проверки редактирования карточек и галереи через API управления."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.exceptions import ValidationError

from catalog.admin.admin_serializers import MAX_PRODUCT_INTEGER, ProductWriteSerializer
from catalog.models import Catalog, Product, ProductImage
from identity.models import User
from orders.models import Order, OrderItem


class AdminCatalogTests(TestCase):
    collection = "/api/manage/products/"

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            login="catalog-editor@example.com",
            password="TestPassword-2026!",
            role=User.Role.ADMIN,
        )
        cls.cards = Catalog.objects.get(code="cards")
        cls.product = Product.objects.create(
            name="Колода",
            catalog=cls.cards,
            price=800,
            stock=5,
            characteristics=[{"name": "Язык", "value": "Русский"}],
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.detail = f"{self.collection}{self.product.pk}/"

    def test_catalog_filter_validates_id_and_includes_drafts(self):
        Product.objects.create(
            name="Чехол", catalog=Catalog.objects.get(code="accessories")
        )
        response = self.client.get(self.collection, {"catalog": self.cards.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["uuid"] for row in response.json()], [str(self.product.pk)]
        )
        for invalid in ("cards", 0, -1, 2**63):
            with self.subTest(catalog=invalid):
                response = self.client.get(self.collection, {"catalog": invalid})
                self.assertEqual(response.status_code, 400)
                self.assertIn("catalog", response.json())

    def test_patch_requires_complete_characteristics_and_keeps_previous_values(self):
        for row in ({}, {"name": "Язык"}, {"value": "Русский"}):
            with self.subTest(row=row):
                response = self.client.patch(
                    self.detail,
                    {"characteristics": [row], "price": 900},
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("characteristics", response.json())
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, 800)
        self.assertEqual(
            self.product.characteristics, [{"name": "Язык", "value": "Русский"}]
        )

    def test_name_taken_after_validation_returns_field_error(self):
        serializer = ProductWriteSerializer(
            data={"name": "Sun", "price": 100, "stock": 1, "catalog": self.cards.pk},
        )
        serializer.is_valid(raise_exception=True)
        Product.objects.create(name="SUN", catalog=self.cards)
        with self.assertRaises(ValidationError) as error:
            serializer.save()
        self.assertIn("name", error.exception.detail)
        self.assertEqual(Product.objects.filter(name__iexact="Sun").count(), 1)

    def test_stock_increase_leaves_room_for_cancelled_reservations(self):
        order = Order.objects.create(
            user=self.admin, number="RESERVED", stock_reserved=True
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            unit_price=self.product.price,
            quantity=2,
        )
        response = self.client.patch(
            self.detail,
            {"stock": MAX_PRODUCT_INTEGER - 1},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("stock", response.json())
        response = self.client.patch(
            self.detail,
            {"stock": MAX_PRODUCT_INTEGER - 2},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["stock"], MAX_PRODUCT_INTEGER - 2)

    def test_invalid_cover_payload_does_not_change_gallery(self):
        image = ProductImage.objects.create(
            product=self.product, img="products/back.png"
        )
        for payload in ([], {"is_primary": False}, {"is_primary": "true"}):
            with self.subTest(payload=payload):
                response = self.client.patch(
                    f"{self.detail}images/{image.pk}/",
                    payload,
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)
        image.refresh_from_db()
        self.assertFalse(image.is_primary)

    def test_upload_and_deletion_repair_legacy_covers_without_empty_images(self):
        blank = ProductImage.objects.create(
            product=self.product, img="", is_primary=True
        )
        first = ProductImage.objects.create(
            product=self.product, img="products/old.png"
        )
        endpoint = f"{self.detail}images/"
        self.assertEqual(
            [row["id"] for row in self.client.get(self.detail).json()["images"]],
            [first.pk],
        )
        response = self.client.patch(
            f"{endpoint}{blank.pk}/",
            {"is_primary": True},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        buffer = BytesIO()
        Image.new("RGB", (1, 1)).save(buffer, format="PNG")
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            response = self.client.post(
                endpoint, {"image": SimpleUploadedFile("photo.png", buffer.getvalue())}
            )
            self.assertEqual(response.status_code, 201)
            self.assertFalse(response.json()["is_primary"])
            first.refresh_from_db()
            self.assertTrue(first.is_primary)
            self.assertEqual(
                self.client.delete(f"{endpoint}{first.pk}/").status_code, 204
            )
            cover = ProductImage.objects.get(product=self.product, is_primary=True)
            self.assertEqual(cover.pk, response.json()["id"])

    def test_image_and_product_deletion_only_remove_files_after_commit(self):
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            for delete_product in (False, True):
                with self.subTest(delete_product=delete_product):
                    image = ProductImage.objects.create(
                        product=self.product,
                        img=SimpleUploadedFile("cover.png", b"test"),
                    )
                    path = Path(image.img.path)
                    url = (
                        self.detail
                        if delete_product
                        else f"{self.detail}images/{image.pk}/"
                    )
                    with self.captureOnCommitCallbacks(execute=True):
                        with transaction.atomic():
                            self.assertEqual(self.client.delete(url).status_code, 204)
                            transaction.set_rollback(True)
                    self.assertTrue(path.is_file())
                    self.assertTrue(ProductImage.objects.filter(pk=image.pk).exists())
                    with self.captureOnCommitCallbacks(execute=True):
                        self.assertEqual(self.client.delete(url).status_code, 204)
                        self.assertTrue(path.is_file())
                    self.assertFalse(path.exists())
