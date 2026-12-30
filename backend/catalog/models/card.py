from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from django.db.models import (
    Model,
    UUIDField,
    CharField,
    TextField,
    JSONField,
    PositiveIntegerField,
    DateTimeField,
    BooleanField,
    CheckConstraint,
    UniqueConstraint,
    Q,
    ForeignKey,
    PROTECT,
)
from django.db.models.functions import Lower

from .catalog import Catalog
from common.database import Schema, get_schema


if TYPE_CHECKING:
    from datetime import datetime
    from uuid import UUID

    from django.db.models.fields.related_descriptors import RelatedManager

    from .image import ProductImage


class Product(Model):
    if TYPE_CHECKING:
        catalog_id: int
        images: RelatedManager[ProductImage]
        cover_images: list[ProductImage]

    uuid: UUIDField[UUID, UUID] = UUIDField(
        verbose_name="Уникальный номер карточки товара",
        primary_key=True,
        default=uuid4,
        editable=False,
    )

    name: CharField[str, str] = CharField(
        verbose_name="Наименование товара",
        max_length=200,
        null=False,
    )

    describe: TextField[str, str] = TextField(verbose_name="Описание товара")

    characteristics = JSONField(
        verbose_name="Характеристики товара",
        default=list,
        blank=True,
    )

    stock: PositiveIntegerField[int, int] = PositiveIntegerField(
        verbose_name="Количество товара", default=0
    )

    price: PositiveIntegerField[int, int] = PositiveIntegerField(
        verbose_name="Цена за товар", default=0
    )

    weight_g = PositiveIntegerField(default=0)
    length_cm = PositiveIntegerField(default=0)
    width_cm = PositiveIntegerField(default=0)
    height_cm = PositiveIntegerField(default=0)

    is_published = BooleanField(
        default=False,
        verbose_name="Опубликован",
    )

    created_at: DateTimeField[datetime, datetime] = DateTimeField(
        verbose_name="Дата создания товара", auto_now_add=True
    )

    catalog = ForeignKey(Catalog, on_delete=PROTECT)

    def __str__(self) -> str:
        return self.name

    class Meta:
        db_table = get_schema(Schema.CATALOG, "card")
        constraints = [
            UniqueConstraint(Lower("name"), name="catalog_product_name_ci_unique"),
            CheckConstraint(
                condition=Q(price__gte=Decimal("0")),
                name="product_price_non_negative",
            ),
        ]
