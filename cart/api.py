from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from django.http import JsonResponse

from catalog.models import ProductCard
from profile_.http import body, endpoint, fail, InvalidInput
from .models import Cart, CartItem, MergeReceipt


def serialize(cart):
    if cart is None:
        return {'items': [], 'total': 0, 'count': 0}
    items = []
    for row in cart.items.select_related('product').prefetch_related('product__images').order_by('uuid'):
        p = row.product
        photos = list(p.images.all())
        photo = next((x for x in photos if x.is_primary), photos[0] if photos else None)
        available = p.is_published and p.stock >= row.quantity
        items.append({'id': str(p.pk), 'name': p.name if p.is_published else 'Товар недоступен',
                      'price': p.price if p.is_published else 0, 'quantity': row.quantity,
                      'stock': p.stock if p.is_published else 0, 'available': available,
                      'image': photo.img.url if p.is_published and photo and photo.img else None})
    return {'items': items, 'count': sum(x['quantity'] for x in items),
            'total': sum(x['price'] * x['quantity'] for x in items if x['available'])}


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


@endpoint(['GET'])
def collection(request):
    return JsonResponse(serialize(Cart.objects.filter(user=request.user).first()))


@endpoint(['POST', 'PUT', 'DELETE'])
@transaction.atomic
def item(request, product_uuid):
    cart = locked_cart(request.user)
    row = CartItem.objects.filter(cart=cart, product_id=product_uuid).first()
    if request.method == 'DELETE':
        if row:
            row.delete()
    else:
        n = quantity(body(request).get('quantity'))
        product = ProductCard.objects.select_for_update().filter(pk=product_uuid, is_published=True).first()
        if product is None:
            return fail('Товар недоступен.', 409)
        if request.method == 'POST':
            n += row.quantity if row else 0
        if n > min(product.stock, 10000):
            return fail('Недостаточно товара в наличии.', 409)
        CartItem.objects.update_or_create(cart=cart, product=product, defaults={'quantity': n})
    cart.save(update_fields=['updated_at'])
    return JsonResponse(serialize(cart))


@endpoint(['POST'])
@transaction.atomic
def merge(request):
    data = body(request)
    token = product_id(data.get('token'))
    items = data.get('items')
    if not isinstance(items, list) or len(items) > 100:
        raise InvalidInput('Некорректный список товаров.')
    validated = {}
    for row in items:
        if not isinstance(row, dict):
            raise InvalidInput('Некорректная позиция.')
        pk = product_id(row.get('id'))
        if pk in validated:
            raise InvalidInput('Дублирующаяся позиция.')
        validated[pk] = quantity(row.get('quantity'))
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
        product = ProductCard.objects.select_for_update().filter(pk=pk, is_published=True).first()
        row = CartItem.objects.filter(cart=cart, product_id=pk).first()
        old = row.quantity if row else 0
        if not product or product.stock <= old:
            adjusted.append(str(pk))
            continue
        new = min(old + validated[pk], product.stock, 10000)
        if new < old + validated[pk]:
            adjusted.append(str(pk))
        CartItem.objects.update_or_create(cart=cart, product=product, defaults={'quantity': new})
    cart.save(update_fields=['updated_at'])
    return JsonResponse({**serialize(cart), 'adjusted': adjusted})
