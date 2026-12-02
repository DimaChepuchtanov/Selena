"""CI-only integration check of 0002 -> 0003 on an empty disposable database."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def verify_upgrade():
    # Fail closed rather than changing any existing database.
    assert not connection.introspection.table_names(), 'Expected a disposable empty database'
    old = [('catalog', '0002_insert_catalog_data')]
    new = [('catalog', '0003_fixed_catalogs')]
    executor = MigrationExecutor(connection)
    executor.migrate(old)
    apps = executor.loader.project_state(old).apps
    Catalog = apps.get_model('catalog', 'ProductCatalog')
    Card = apps.get_model('catalog', 'ProductCard')
    Image = apps.get_model('catalog', 'ProductImage')
    cards = Catalog.objects.get(name='Колоды')
    original_id = cards.pk
    duplicate = Catalog.objects.create(name='Оракулы')
    extra = Catalog.objects.create(name='Другой каталог')
    Catalog.objects.create(name='Пустой каталог')
    item = Card.objects.create(catalog=duplicate, name='Historical card', describe='Old',
                               price=700, stock=2, is_published=True)
    item_id = item.pk
    image = Image.objects.create(product=item, img='products/historical.png', is_primary=True)
    image_id = image.pk
    blocked = Card.objects.create(catalog=extra, name='Unclassified item', describe='Old',
                                  price=100, stock=1, is_published=True)
    blocked_id = blocked.pk
    try:
        MigrationExecutor(connection).migrate(new)
    except RuntimeError as error:
        assert 'Cannot migrate populated unrecognized catalogs' in str(error)
    else:
        raise AssertionError('Expected migration to refuse ambiguous populated category')
    assert Card.objects.count() == 2 and Catalog.objects.count() == 5
    blocked.catalog = cards
    blocked.save(update_fields=['catalog'])
    executor = MigrationExecutor(connection)
    executor.migrate(new)
    apps = executor.loader.project_state(new).apps
    Catalog = apps.get_model('catalog', 'ProductCatalog')
    Card = apps.get_model('catalog', 'ProductCard')
    Image = apps.get_model('catalog', 'ProductImage')
    assert Catalog.objects.count() == 2
    assert Catalog.objects.get(code='cards').pk == original_id
    assert Card.objects.get(pk=item_id).catalog_id == original_id
    assert Card.objects.get(pk=blocked_id).catalog_id == original_id
    assert Image.objects.get(pk=image_id).product_id == item_id
    print('PASS legacy migration preserves products, IDs and photos; ambiguous populated categories rejected')
