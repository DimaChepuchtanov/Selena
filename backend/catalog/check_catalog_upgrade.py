"""Проверка обновления старой схемы каталога на пустой базе в CI."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def verify_upgrade() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT EXISTS (SELECT FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema'))"
        )
        if cursor.fetchone()[0]:
            raise RuntimeError("Для проверки миграций нужна пустая временная база.")

    legacy = (
        MigrationExecutor(connection)
        .migrate([("catalog", "0002_insert_catalog_data")])
        .apps
    )
    catalogs = legacy.get_model("catalog", "ProductCatalog").objects
    products = legacy.get_model("catalog", "ProductCard").objects
    cards = catalogs.get(name="Колоды")
    alias = catalogs.create(name="Оракулы")
    unknown = catalogs.create(name="Другой каталог")
    item = products.create(catalog=alias, name="Оракул", price=700, stock=2)
    photo = legacy.get_model("catalog", "ProductImage").objects.create(
        product=item, img="products/historical.png", is_primary=True
    )
    other = products.create(catalog=unknown, name="ОРАКУЛ", price=100, stock=1)
    previous = [
        ("catalog", "0005_product_characteristics"),
        ("identity", "0009_store_user_role"),
        ("cart", "0002_selection_and_mutation"),
        ("orders", "0005_bot_buttons"),
    ]
    try:
        MigrationExecutor(connection).migrate(previous)
    except RuntimeError as error:
        if "Cannot migrate populated unrecognized catalogs" not in str(error):
            raise
    else:
        raise AssertionError(
            "Неизвестный каталог с товарами должен остановить миграцию."
        )
    products.filter(pk=other.pk).update(catalog=cards)

    MigrationExecutor(connection).migrate(previous)
    old = MigrationExecutor(connection).loader.project_state(previous).apps
    user = old.get_model("identity", "User").objects.create(login="upgrade@example.com")
    cart = old.get_model("cart", "Cart").objects.create(user=user)
    cart_item = old.get_model("cart", "CartItem").objects.create(
        cart=cart, product_id=item.pk, quantity=1
    )
    order = old.get_model("orders", "Order").objects.create(user=user, number="UPGRADE")
    order_item = old.get_model("orders", "OrderItem").objects.create(
        order=order,
        product_id=item.pk,
        product_name=item.name,
        unit_price=700,
        quantity=1,
    )
    current = [("catalog", "0006_product_and_catalog")]
    try:
        MigrationExecutor(connection).migrate(current)
    except RuntimeError as error:
        if "Переименуйте дубликаты" not in str(error):
            raise
    else:
        raise AssertionError("Повторяющиеся названия должны остановить миграцию.")
    old_products = old.get_model("catalog", "ProductCard").objects
    assert old_products.count() == 2
    old_products.filter(pk=other.pk).update(name="Другой оракул")

    MigrationExecutor(connection).migrate(current)
    MigrationExecutor(connection).migrate(previous)
    MigrationExecutor(connection).migrate(current)
    new = MigrationExecutor(connection).loader.project_state(previous + current).apps
    categories = new.get_model("catalog", "Catalog").objects
    assert categories.count() == 2
    assert categories.get(code="cards").pk == cards.pk
    product = new.get_model("catalog", "Product").objects.get(pk=item.pk)
    assert product.catalog_id == cards.pk
    assert product.price == 700 and product.stock == 2
    assert (
        new.get_model("catalog", "ProductImage").objects.get(pk=photo.pk).product
        == product
    )
    assert (
        new.get_model("cart", "CartItem").objects.get(pk=cart_item.pk).product
        == product
    )
    assert (
        new.get_model("orders", "OrderItem").objects.get(pk=order_item.pk).product
        == product
    )
    print(
        "PASS catalog upgrade, rollback, product IDs, images, cart and order references"
    )
