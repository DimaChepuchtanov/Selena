from __future__ import annotations

from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from catalog.models import ProductCard
from profile_.http import body, endpoint, fail, InvalidInput
from cart.models import Cart, CartItem, CartMutation, MergeReceipt


def product_snapshot(pk, product, n, selected=True):
    visible = product is not None and product.is_published
    photos = list(product.images.all()) if visible else []
    photo = next((x for x in photos if x.is_primary), photos[0] if photos else None)
    stock = product.stock if visible else 0
    reason = ('unavailable' if not visible else 'out_of_stock' if stock == 0 else
              'insufficient_stock' if n > stock else '')
    return {'id': str(pk), 'name': product.name if visible else 'Товар недоступен',
            'price': product.price if visible else 0, 'quantity': n, 'stock': stock,
            'selected': selected, 'available': not reason, 'reason': reason,
            'image': photo.img.url if photo and photo.img else None}


def totals(items):
    chosen = [x for x in items if x['available'] and x['selected']]
    return {'items': items, 'count': sum(x['quantity'] for x in items),
            'total': sum(x['price'] * x['quantity'] for x in items if x['available']),
            'selected_total': sum(x['price'] * x['quantity'] for x in chosen),
            'selected_count': sum(x['quantity'] for x in chosen)}


def serialize(cart):
    rows = [] if cart is None else cart.items.select_related('product').prefetch_related('product__images').order_by('uuid')
    return totals([product_snapshot(row.product_id, row.product, row.quantity, row.selected) for row in rows])


def locked_cart(user):
    get_user_model().objects.select_for_update().get(pk=user.pk)
    return Cart.objects.get_or_create(user=user)[0]


def quantity(value):
    if type(value) is not int or not 1 <= value <= 10000:
        raise InvalidInput('Количество должно быть целым числом от 1 до 10000.')
    return value


def product_id(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError):
        raise InvalidInput('Некорректный идентификатор товара.') from None


def selection(value):
    if type(value) is not bool:
        raise InvalidInput('Некорректное значение выбора товара.')
    return value


def parse_items(items):
    if not isinstance(items, list) or len(items) > 100:
        raise InvalidInput('Некорректный список товаров.')
    validated = {}
    for row in items:
        if not isinstance(row, dict):
            raise InvalidInput('Некорректная позиция.')
        pk = product_id(row.get('id'))
        if pk in validated:
            raise InvalidInput('Дублирующаяся позиция.')
        validated[pk] = (quantity(row.get('quantity')), selection(row.get('selected', True)))
    return validated


@never_cache
@require_POST
def quote(request):
    """Public, read-only reconciliation of guest cart IDs and quantities."""
    try:
        validated = parse_items(body(request).get('items'))
    except InvalidInput as error:
        return fail(error)
    products = ProductCard.objects.filter(pk__in=validated, is_published=True).prefetch_related('images').in_bulk()
    return JsonResponse(totals([product_snapshot(pk, products.get(pk), n, chosen)
                               for pk, (n, chosen) in validated.items()]))


@endpoint(['GET', 'DELETE', 'PATCH'])
@transaction.atomic
def collection(request):
    if request.method == 'GET':
        return JsonResponse(serialize(Cart.objects.filter(user=request.user).first()))
    cart = locked_cart(request.user)
    if request.method == 'DELETE':
        cart.items.all().delete()
    else:
        data = body(request)
        selected = selection(data.get('selected'))
        ids = data.get('ids')
        if not isinstance(ids, list) or len(ids) > 100:
            raise InvalidInput('Некорректный список товаров.')
        cart.items.filter(product_id__in=[product_id(x) for x in ids]).update(selected=selected)
    cart.save(update_fields=['updated_at'])
    return JsonResponse(serialize(cart))


@endpoint(['POST', 'PUT', 'DELETE', 'PATCH'])
@transaction.atomic
def item(request, product_uuid):
    cart = locked_cart(request.user)
    row = CartItem.objects.filter(cart=cart, product_id=product_uuid).first()
    if request.method == 'DELETE':
        if row:
            row.delete()
    else:
        data = body(request)
        method = request.method
        chosen = None
        if method == 'PATCH':
            if set(data) - {'selected', 'delta', 'token'} or ('selected' in data) == ('delta' in data):
                raise InvalidInput('Укажите выбор или изменение количества.')
            if 'selected' in data:
                chosen = selection(data['selected'])
                n = None
            else:
                n = data['delta']
                if type(n) is not int or n not in (-1, 1):
                    raise InvalidInput('Допустимое изменение количества: -1 или 1.')
        else:
            n = quantity(data.get('quantity'))
        token = product_id(data['token']) if 'token' in data else None
        fingerprint = f'{method}:{product_uuid}:{n}:{chosen}'
        if token:
            receipt = CartMutation.objects.filter(cart=cart, token=token).first()
            if receipt:
                if receipt.fingerprint != fingerprint:
                    return fail('Ключ запроса уже использован.', 409)
                return JsonResponse(serialize(cart))
        if chosen is not None:
            if row is None:
                return fail('Товар уже удалён из корзины.', 409)
            row.selected = chosen
            row.save(update_fields=['selected'])
        else:
            if method == 'PATCH' and row is None:
                return fail('Товар уже удалён из корзины.', 409)
            product = ProductCard.objects.select_for_update().filter(pk=product_uuid, is_published=True).first()
            if product is None:
                return fail('Товар недоступен.', 409)
            old = row.quantity if row else 0
            if method in ('POST', 'PATCH'):
                n += old
            if n < 1:
                return fail('Минимальное количество — 1.', 409)
            # Permit gradual reductions of a quantity that exceeds current stock.
            if n > min(product.stock, 10000) and not (row and n < old):
                return fail('Недостаточно товара в наличии.', 409)
            if not row and cart.items.count() >= 100:
                return fail('В корзине не может быть больше 100 разных товаров.', 409)
            CartItem.objects.update_or_create(cart=cart, product=product, defaults={'quantity': n})
        if token:
            CartMutation.objects.create(cart=cart, token=token, fingerprint=fingerprint)
    cart.save(update_fields=['updated_at'])
    return JsonResponse(serialize(cart))


@endpoint(['POST'])
@transaction.atomic
def merge(request):
    data = body(request)
    token = product_id(data.get('token'))
    validated = parse_items(data.get('items'))
    cart = locked_cart(request.user)
    try:
        with transaction.atomic():
            receipt, created = MergeReceipt.objects.get_or_create(token=token, defaults={'cart': cart})
    except IntegrityError:
        return fail('Не удалось объединить корзину.', 409)
    if receipt.cart_id != cart.pk:
        return fail('Этот перенос уже выполнен для другого аккаунта.', 409)
    if not created:
        return JsonResponse(serialize(cart))
    adjusted = []
    for pk in sorted(validated):
        n, selected = validated[pk]
        product = ProductCard.objects.select_for_update().filter(pk=pk, is_published=True).first()
        row = CartItem.objects.filter(cart=cart, product_id=pk).first()
        old = row.quantity if row else 0
        if not product or product.stock <= old or (not row and cart.items.count() >= 100):
            adjusted.append(str(pk))
            continue
        new = min(old + n, product.stock, 10000)
        if new < old + n:
            adjusted.append(str(pk))
        CartItem.objects.update_or_create(cart=cart, product=product,
                                         defaults={'quantity': new, 'selected': row.selected if row else selected})
    cart.save(update_fields=['updated_at'])
    return JsonResponse({**serialize(cart), 'adjusted': adjusted})
