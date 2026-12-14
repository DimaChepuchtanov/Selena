"""Server-authoritative checkout; stock is available-to-sell, not physical stock."""
from datetime import timedelta
import hashlib
import json
from uuid import uuid4

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone
from notifications.service import notify_order, order_links

from cart.api import locked_cart, product_id
from cart.models import Cart
from catalog.models import ProductCard
from delivery.api import clean
from profile_.http import body, fail, InvalidInput
from .models import Order, OrderItem, OrderStatusHistory

SALT = 'selena.checkout.v1'


def snapshot(cart, lock=False):
    rows = list(cart.items.filter(selected=True).order_by('product_id')) if cart else []
    products = ProductCard.objects.filter(pk__in=[r.product_id for r in rows]).order_by('pk')
    if lock:
        products = products.select_for_update()
    by_id = {p.pk: p for p in products}
    chosen, excluded = [], []
    for row in rows:
        p = by_id.get(row.product_id)
        if not p or not p.is_published or row.quantity > p.stock:
            excluded.append(str(row.product_id))
        else:
            chosen.append({'id': str(p.pk), 'name': p.name, 'price': p.price, 'quantity': row.quantity, 'package': {k: getattr(p, k) for k in ('weight_g','length_cm','width_cm','height_cm')}})
    return chosen, excluded, by_id


def quote_data(user, items):
    digest = hashlib.sha256(json.dumps(items, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {'owner': str(user.pk), 'digest': digest}


def preview(request):
    cart = Cart.objects.filter(user=request.user).first()
    items, excluded, _ = snapshot(cart)
    return JsonResponse({'enabled': settings.ORDER_CHECKOUT_ENABLED, 'messenger_ready': order_links(request.user).exists(), 'items': items,
                         'excluded': excluded, 'total': sum(x['price'] * x['quantity'] for x in items),
                         'quote': signing.dumps(quote_data(request.user, items), salt=SALT)})


@transaction.atomic
def create_order(request, serialize):
    if not settings.ORDER_CHECKOUT_ENABLED:
        return fail('Оформление заказов пока недоступно.', 403)
    data = body(request)
    if set(data) != {'token', 'quote', 'service', 'delivery', 'comment'}:
        raise InvalidInput('Некорректные поля заказа.')
    token = product_id(data['token'])
    service, delivery, comment = data['service'], data['delivery'], data['comment']
    if not isinstance(service, str) or not isinstance(delivery, dict) or not isinstance(comment, str) or len(comment) > 1000:
        raise InvalidInput('Некорректные данные заказа.')
    if not isinstance(data['quote'], str) or len(data['quote']) > 50000:
        raise InvalidInput('Некорректный расчёт заказа.')
    delivery = clean(service, delivery)
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cart = locked_cart(request.user)
    previous = Order.objects.filter(user=request.user, checkout_token=token).first()
    if previous:
        if previous.checkout_fingerprint != fingerprint:
            return fail('Этот ключ оформления уже использован.', 409)
        return JsonResponse(serialize(previous, detail=True))
    if not order_links(request.user).exists():
        return fail('Подтвердите хотя бы один доступный мессенджер в профиле.' if settings.TELEGRAM_ENABLED else 'Подключите ВКонтакте в профиле.', 409)
    try:
        quote = signing.loads(data['quote'], salt=SALT, max_age=900)
    except signing.BadSignature:
        return fail('Расчёт заказа устарел. Обновите его.', 409)
    items, _, products = snapshot(cart, lock=True)
    if quote != quote_data(request.user, items) or not items:
        return fail('Корзина, цены или наличие изменились. Обновите расчёт.', 409)
    order = Order.objects.create(
        number='SZ-' + uuid4().hex.upper(), user=request.user, checkout_token=token,
        checkout_fingerprint=fingerprint, stock_reserved=True,
        payment_status='not_invoiced', reserve_until=timezone.now() + timedelta(hours=24),
        total=sum(x['price'] * x['quantity'] for x in items),
        delivery_snapshot={'service': service, **delivery}, customer_comment=comment.strip(),
    )
    for item in items:
        pk = product_id(item['id'])
        product = products[pk]
        ProductCard.objects.filter(pk=pk).update(stock=F('stock') - item['quantity'])
        OrderItem.objects.create(order=order, product=product, product_name=item['name'],
                                 unit_price=item['price'], quantity=item['quantity'], package_snapshot=item['package'])
    cart.items.filter(product_id__in=[product_id(x['id']) for x in items]).delete()
    cart.save(update_fields=['updated_at'])
    OrderStatusHistory.objects.create(order=order, status=order.status, changed_by=request.user)
    notify_order(order, 'created')
    return JsonResponse(serialize(order, detail=True), status=201)


def release_stock(order):
    # Legacy orders have no reservation. A locked order row makes release idempotent.
    if not order.stock_reserved:
        return
    rows = list(order.items.exclude(product_id=None).order_by('product_id'))
    products = ProductCard.objects.select_for_update().filter(pk__in=[r.product_id for r in rows]).order_by('pk')
    existing = {p.pk for p in products}
    for row in rows:
        if row.product_id in existing:
            ProductCard.objects.filter(pk=row.product_id).update(stock=F('stock') + row.quantity)
    order.stock_reserved = False
