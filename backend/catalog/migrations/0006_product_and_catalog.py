from django.db import migrations, models
from django.db.models.functions import Lower


def check_product_names(apps, schema_editor):
    products = apps.get_model("catalog", "Product").objects.using(
        schema_editor.connection.alias
    )
    duplicates = (
        products.values(normalized=Lower("name"))
        .annotate(total=models.Count("pk"))
        .filter(total__gt=1)
        .order_by("normalized")
    )
    examples = list(duplicates.values_list("normalized", flat=True)[:5])
    if examples:
        raise RuntimeError(
            "Названия товаров совпадают без учёта регистра. "
            f"Переименуйте дубликаты и повторите миграцию. Примеры: {examples}"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0005_product_characteristics"),
        # Both foreign keys were created against ProductCard.
        ("cart", "0001_initial"),
        ("orders", "0001_initial"),
        # sqlmigrate loads their user relations without the squashed initial migration.
        ("identity", "0003_create_user_model"),
    ]

    operations = [
        # Rename the referencing model first so the reverse order also resolves both FKs.
        migrations.RenameModel("ProductCard", "Product"),
        migrations.RenameModel("ProductCatalog", "Catalog"),
        migrations.RunPython(check_product_names, migrations.RunPython.noop),
        # The product schema is outside search_path. Qualify the index on rollback.
        migrations.RunSQL(
            'CREATE UNIQUE INDEX "catalog_product_name_ci_unique" '
            'ON "product"."card" (LOWER("name"))',
            reverse_sql='DROP INDEX "product"."catalog_product_name_ci_unique"',
            state_operations=[
                migrations.AddConstraint(
                    model_name="product",
                    constraint=models.UniqueConstraint(
                        Lower("name"), name="catalog_product_name_ci_unique"
                    ),
                ),
            ],
        ),
    ]
