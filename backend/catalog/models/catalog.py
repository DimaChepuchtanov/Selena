from django.db import models


class ProductCatalog(models.Model):
    class Code(models.TextChoices):
        CARDS = 'cards', 'Карточки'
        ACCESSORIES = 'accessories', 'Аксессуары'

    id = models.BigAutoField(primary_key=True, verbose_name="Уникальный номер каталога")
    name = models.CharField(verbose_name="Наименование каталога", max_length=255)
    code = models.CharField(max_length=16, choices=Code.choices, unique=True)

    def __str__(self):
        return self.name[:20]

    class Meta:
        db_table = '"product"."catalog"'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(code='cards', name='Карточки') |
                          models.Q(code='accessories', name='Аксессуары'),
                name='catalog_fixed_code_name',
            ),
        ]
