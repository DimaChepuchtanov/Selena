from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.db.models import (
    Model,
    ImageField,
    ForeignKey,
    BooleanField,
    CASCADE,
    UniqueConstraint,
    Q,
)

from .card import Product
from common.database import Schema, get_schema


class ProductImage(Model):
    if TYPE_CHECKING:
        product_id: UUID

    def product_image_path(self, filename: str) -> str:
        extension = Path(filename).suffix.lower()
        return f"products/{self.product_id}/{uuid4().hex}{extension}"

    @classmethod
    def gallery(cls):
        """Первая доступная фотография служит обложкой, если основная не назначена."""
        return cls.objects.exclude(img="").order_by("-is_primary", "id")

    product = ForeignKey(Product, on_delete=CASCADE, related_name="images")

    img = ImageField(
        upload_to=product_image_path, verbose_name="Изображение", max_length=255
    )

    is_primary = BooleanField(verbose_name="Главное фото", default=False)

    def __str__(self) -> str:
        return f"Фото для {self.product}"

    class Meta:
        db_table = get_schema(Schema.CATALOG, "images")
        constraints = [
            UniqueConstraint(
                fields=["product"],
                condition=Q(is_primary=True),
                name="unique_primary_image_per_product",
            )
        ]
