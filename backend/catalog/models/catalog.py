from __future__ import annotations

from django.db.models import (
    Model,
    TextChoices,
    BigAutoField,
    CharField,
    CheckConstraint,
    Q
)

from common.database import Schema, get_schema


class ProductCatalog(Model):
    class Code(TextChoices):
        CARDS = 'cards', 'Карточки'
        ACCESSORIES = 'accessories', 'Аксессуары'

    id = BigAutoField(primary_key=True, verbose_name="Уникальный номер каталога")
    name = CharField(verbose_name="Наименование каталога", max_length=255)
    code = CharField(max_length=16, choices=Code.choices, unique=True)

    def __str__(self):
        return self.name[:20]

    class Meta:
        db_table = get_schema(Schema.CATALOG, "catalog")
        constraints = [
            CheckConstraint(
                condition=Q(code='cards', name='Карточки') |
                          Q(code='accessories', name='Аксессуары'),
                name='catalog_fixed_code_name',
            ),
        ]


Catalog = ProductCatalog
