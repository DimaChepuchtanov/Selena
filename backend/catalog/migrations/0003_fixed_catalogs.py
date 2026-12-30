from django.db import migrations, models
import django.db.models.deletion


ALIASES = {
    "колоды": "cards",
    "карточки": "cards",
    "колоды таро": "cards",
    "таро": "cards",
    "оракулы": "cards",
    "аксессуары": "accessories",
}
NAMES = {"cards": "Карточки", "accessories": "Аксессуары"}


def normalize_catalogs(apps, schema_editor):
    Catalog = apps.get_model("catalog", "ProductCatalog")
    Card = apps.get_model("catalog", "ProductCard")
    alias = schema_editor.connection.alias
    catalogs = Catalog.objects.using(alias)
    products = Card.objects.using(alias)
    groups = {code: [] for code in NAMES}
    extra = []
    for row in catalogs.order_by("pk"):
        code = ALIASES.get(row.name.strip().casefold())
        if code:
            groups[code].append(row)
        else:
            extra.append(row)
    blocked = [
        (row.pk, row.name)
        for row in extra
        if products.filter(catalog_id=row.pk).exists()
    ]
    if blocked:
        raise RuntimeError(
            f"Cannot migrate populated unrecognized catalogs: {blocked}. "
            "Move their products to Колоды/Карточки or Аксессуары in the previous version, "
            "then run migrate again. No products were deleted."
        )
    for code, name in NAMES.items():
        rows = groups[code]
        original = "Колоды" if code == "cards" else "Аксессуары"
        canonical = next(
            (r for r in rows if r.name == original), rows[0] if rows else None
        )
        if canonical is None:
            catalogs.create(name=name, code=code)
            continue
        for row in rows:
            if row.pk != canonical.pk:
                products.filter(catalog_id=row.pk).update(catalog_id=canonical.pk)
                row.delete(using=alias)
        canonical.name = name
        canonical.code = code
        canonical.save(using=alias, update_fields=["name", "code"])
    for row in extra:
        row.delete(using=alias)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_insert_catalog_data")]
    operations = [
        migrations.AddField(
            model_name="productcatalog",
            name="code",
            field=models.CharField(max_length=16, null=True),
        ),
        migrations.RunPython(normalize_catalogs),
        # Flush deferred FK checks before altering tables in the same transaction.
        migrations.RunSQL(
            "SET CONSTRAINTS ALL IMMEDIATE", reverse_sql=migrations.RunSQL.noop
        ),
        migrations.AlterField(
            model_name="productcatalog",
            name="code",
            field=models.CharField(
                max_length=16,
                unique=True,
                choices=[("cards", "Карточки"), ("accessories", "Аксессуары")],
            ),
        ),
        migrations.AddConstraint(
            model_name="productcatalog",
            constraint=models.CheckConstraint(
                condition=models.Q(code="cards", name="Карточки")
                | models.Q(code="accessories", name="Аксессуары"),
                name="catalog_fixed_code_name",
            ),
        ),
        migrations.AlterField(
            model_name="productcard",
            name="catalog",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, to="catalog.productcatalog"
            ),
        ),
    ]
