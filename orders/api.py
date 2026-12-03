from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from notifications.service import notify_order
from delivery.shipping import shipment_public, shipment_locked
from .models import SellerPayment
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from profile_.http import endpoint, body, fail, InvalidInput
from .models import Order, OrderStatusHistory
from .checkout import create_order, preview, release_stock

TERMINAL = ('delivered', 'cancelled')
TRANSITIONS = {
    'pending': ['negotiating', 'accepted', 'cancelled'],
    'negotiating': ['accepted', 'cancelled'],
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
            'shipment': shipment_public(order, admin),
            'can_cancel': order.status in ('pending', 'negotiating', 'accepted'),
            'payment_status': order.payment_status, 'shipping_cost': order.shipping_cost,
            'amount_due': order.total + order.shipping_cost if order.shipping_cost is not None else None,
            'reserve_until': order.reserve_until.isoformat() if order.reserve_until else None,
            'items': [{'name': i.product_name, 'price': i.unit_price, 'quantity': i.quantity,
                       'product_id': str(i.product_id) if i.product_id else None} for i in order.items.all()]}
    if detail:
        data['delivery'] = order.delivery_snapshot
        data['comment'] = order.customer_comment
        if order.payment_status == 'awaiting' and order.reserve_until and order.reserve_until > timezone.now():
            data['payment_details'] = order.payment_details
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
    if shipment_locked(order):
        return fail('Отправление оформлено. Обратитесь к администратору.', 409)
    if order.status not in ('pending', 'negotiating', 'accepted'):
        return fail('Самостоятельная отмена доступна до начала сборки.', 409)
    cancel_locked(order, request.user)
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


def cancel_locked(order, actor=None):
    release_stock(order)
    order.status = 'cancelled'
    if order.payment_status == 'paid':
        order.payment_status = 'refund_pending'
    elif order.payment_status in ('awaiting', 'not_invoiced'):
        order.payment_status = 'void'
    order.save(update_fields=['status', 'stock_reserved', 'payment_status', 'updated_at'])
    OrderStatusHistory.objects.create(order=order, status='cancelled', changed_by=actor)
    notify_order(order, 'cancelled')


@transaction.atomic
def expire_one(order_id):
    order = Order.objects.select_for_update().filter(pk=order_id).first()
    if (order and order.stock_reserved and order.reserve_until and
            order.reserve_until <= timezone.now() and
            order.payment_status in ('not_invoiced', 'awaiting') and
            order.status in ('pending', 'negotiating', 'accepted')):
        cancel_locked(order)
        return True
    return False


def expire_due():
    ids = list(Order.objects.filter(stock_reserved=True, reserve_until__lte=timezone.now(),
                                    payment_status__in=['not_invoiced', 'awaiting'],
                                    status__in=['pending', 'negotiating', 'accepted']).values_list('pk', flat=True)[:200])
    return sum(expire_one(pk) for pk in ids)


@endpoint(['GET', 'PATCH'], admin=True)
@transaction.atomic
def admin_detail(request, order_uuid):
    order = get_object_or_404(Order.objects.select_for_update(), pk=order_uuid)
    if request.method == 'GET':
        return JsonResponse(serialize(order, detail=True, admin=True))
    data = body(request)
    if set(data) - {'status', 'tracking_number', 'shipping_cost', 'payment_action'}:
        raise InvalidInput('Неизвестное поле заказа.')
    if (order.stock_reserved and order.reserve_until and order.reserve_until <= timezone.now()
            and order.payment_status in ('not_invoiced', 'awaiting')):
        cancel_locked(order)
        return fail('Резерв истёк. Заказ отменён.', 409)
    target = data.get('status', order.status)
    action = data.get('payment_action')
    if not isinstance(target, str) or (target != order.status and target not in TRANSITIONS.get(order.status, [])):
        return fail('Недопустимый переход статуса.', 409)
    if action is not None and action not in ('paid', 'refunded'):
        raise InvalidInput('Неизвестное действие оплаты.')
    if action and (target != order.status or 'shipping_cost' in data):
        raise InvalidInput('Подтвердите оплату отдельным действием.')
    if 'shipping_cost' in data and not (target == 'accepted' and order.status in ('pending', 'negotiating')):
        raise InvalidInput('Стоимость доставки устанавливается при подтверждении.')
    if target == 'shipped' and (order.shipment.get('state') in ('creating','unknown') or order.shipment.get('batch_state') in ('creating','unknown')):
        return fail('Сначала сверьте отправление у перевозчика.',409)
    if target == 'cancelled' and shipment_locked(order):
        return fail('Сначала урегулируйте отправление у перевозчика и снимите блокировку.', 409)
    tracking_changed = False
    if 'tracking_number' in data:
        tracking = data['tracking_number']
        if not isinstance(tracking, str) or len(tracking) > 100:
            raise InvalidInput('Некорректный трек-номер.')
        if order.status in TERMINAL:
            return fail('Заказ закрыт.', 409)
        if tracking.strip() != order.tracking_number and shipment_locked(order):
            return fail('Трек-номер управляется перевозчиком. Используйте раздел доставки.', 409)
        tracking_changed = tracking.strip() != order.tracking_number
        if tracking_changed:
            order.shipment = {'state':'manual'} if tracking.strip() else {}
            order.tracking_due = timezone.now() if tracking.strip() else None
        order.tracking_number = tracking.strip()
    event = None
    if action == 'paid':
        if order.payment_status == 'paid':
            return JsonResponse(serialize(order, detail=True, admin=True))
        if order.status != 'accepted' or order.payment_status != 'awaiting':
            return fail('Сначала подтвердите заказ и выставьте реквизиты.', 409)
        order.payment_status = 'paid'
        event = 'paid'
    elif action == 'refunded':
        if order.payment_status == 'refunded':
            return JsonResponse(serialize(order, detail=True, admin=True))
        if order.status != 'cancelled' or order.payment_status != 'refund_pending':
            return fail('Нет ожидающего возврата.', 409)
        order.payment_status = 'refunded'
        event = 'refunded'
    if target != order.status:
        if target == 'cancelled':
            cancel_locked(order, request.user)
            return JsonResponse(serialize(order, detail=True, admin=True))
        if target == 'accepted' and order.payment_status != 'legacy':
            cost = data.get('shipping_cost')
            if type(cost) is not int or not 0 <= cost <= 10000000:
                raise InvalidInput('Укажите согласованную стоимость доставки, в целых рублях.')
            details = SellerPayment.objects.filter(pk=1).values_list('details', flat=True).first()
            if not details or not details.strip():
                return fail('Сначала настройте реквизиты продавца.', 409)
            order.shipping_cost = cost
            order.payment_details = details
            order.payment_status = 'awaiting'
        if target == 'assembling' and order.payment_status not in ('paid', 'legacy'):
            return fail('Подтвердите получение оплаты.', 409)
        if target == 'shipped':
            order.stock_reserved = False
        order.status = target
        OrderStatusHistory.objects.create(order=order, status=target, changed_by=request.user)
        event = target
    order.save(update_fields=['status','tracking_number','stock_reserved','payment_status','shipping_cost','payment_details','shipment','tracking_due','updated_at'])
    if event or tracking_changed:
        notify_order(order, event or 'tracking')
    return JsonResponse(serialize(order, detail=True, admin=True))
