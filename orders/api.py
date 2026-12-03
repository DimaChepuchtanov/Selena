from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from profile_.http import endpoint, body, fail, InvalidInput
from .models import Order, OrderStatusHistory
from .checkout import create_order, preview, release_stock

TERMINAL = ('delivered', 'cancelled')
TRANSITIONS = {
    'pending': ['accepted', 'cancelled'],
    'accepted': ['assembling', 'cancelled'],
    'assembling': ['shipped', 'cancelled'],
    'shipped': ['delivered'],
    'delivered': [],
    'cancelled': [],
}


def serialize(order, detail=False, admin=False):
    data = {'uuid': str(order.pk), 'number': order.number, 'status': order.status,
            'total': order.total, 'created_at': order.created_at.isoformat(),
            'tracking_number': order.tracking_number,
            'can_cancel': order.status in ('pending', 'accepted'),
            'items': [{'name': i.product_name, 'price': i.unit_price, 'quantity': i.quantity,
                       'product_id': str(i.product_id) if i.product_id else None} for i in order.items.all()]}
    if detail:
        data['delivery'] = order.delivery_snapshot
        data['comment'] = order.customer_comment
        data['history'] = [{'status': h.status, 'changed_at': h.changed_at.isoformat()}
                           for h in order.history.order_by('changed_at', 'uuid')]
    if admin:
        data['customer'] = order.user.login
        data['next_statuses'] = TRANSITIONS.get(order.status, [])
    return data


@endpoint(['GET', 'POST'])
def collection(request):
    if request.method == 'POST':
        return create_order(request, serialize)
    qs = Order.objects.filter(user=request.user).prefetch_related('items').order_by('-created_at')
    scope = request.GET.get('scope', 'active')
    if scope == 'active':
        qs = qs.exclude(status__in=TERMINAL)
    elif scope == 'history':
        qs = qs.filter(status__in=TERMINAL)
    else:
        raise InvalidInput('Неизвестный раздел заказов.')
    return JsonResponse({'results': [serialize(o) for o in qs]})


@endpoint(['GET'])
def detail(request, order_uuid):
    order = get_object_or_404(Order.objects.filter(user=request.user), pk=order_uuid)
    return JsonResponse(serialize(order, detail=True))


@endpoint(['GET'])
def checkout_preview(request):
    return preview(request)


@endpoint(['POST'])
@transaction.atomic
def cancel(request, order_uuid):
    order = get_object_or_404(Order.objects.select_for_update().filter(user=request.user), pk=order_uuid)
    if order.status == 'cancelled':
        return JsonResponse(serialize(order, detail=True))
    if order.status not in ('pending', 'accepted'):
        return fail('Самостоятельная отмена доступна до начала сборки.', 409)
    release_stock(order)
    order.status = 'cancelled'
    order.save(update_fields=['status', 'stock_reserved', 'updated_at'])
    OrderStatusHistory.objects.create(order=order, status='cancelled', changed_by=request.user)
    return JsonResponse(serialize(order, detail=True))


@endpoint(['GET'], admin=True)
def admin_collection(request):
    qs = Order.objects.select_related('user').prefetch_related('items').order_by('-created_at')
    status = request.GET.get('status', '')
    if status:
        if status not in TRANSITIONS:
            raise InvalidInput('Неизвестный статус.')
        qs = qs.filter(status=status)
    search = request.GET.get('q', '').strip()[:200]
    if search:
        qs = qs.filter(Q(number__icontains=search) | Q(user__login__icontains=search))
    return JsonResponse({'results': [serialize(o, admin=True, detail=True) for o in qs]})


@endpoint(['GET', 'PATCH'], admin=True)
@transaction.atomic
def admin_detail(request, order_uuid):
    order = get_object_or_404(Order.objects.select_for_update(), pk=order_uuid)
    if request.method == 'PATCH':
        data = body(request)
        if set(data) - {'status', 'tracking_number'}:
            raise InvalidInput('Неизвестное поле заказа.')
        target = data.get('status', order.status)
        if not isinstance(target, str) or (target != order.status and target not in TRANSITIONS.get(order.status, [])):
            return fail('Недопустимый переход статуса.', 409)
        if 'tracking_number' in data:
            tracking = data['tracking_number']
            if not isinstance(tracking, str) or len(tracking) > 100:
                raise InvalidInput('Некорректный трек-номер.')
            if order.status in TERMINAL:
                return fail('Заказ закрыт.', 409)
            order.tracking_number = tracking.strip()
        if target != order.status:
            if target == 'cancelled':
                release_stock(order)
            elif target == 'shipped':
                order.stock_reserved = False
            order.status = target
            OrderStatusHistory.objects.create(order=order, status=target, changed_by=request.user)
        order.save(update_fields=['status', 'tracking_number', 'stock_reserved', 'updated_at'])
    return JsonResponse(serialize(order, detail=True, admin=True))
