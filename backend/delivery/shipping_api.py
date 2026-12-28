from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse,HttpResponse
from django.shortcuts import get_object_or_404
from django.db import transaction
from backend.profile_.http import endpoint, body, fail, InvalidInput
from backend.cart.models import Cart
from backend.orders.models import Order
from . import carriers
from .api import clean
from . import shipping


def limited(request, key, count=20):
    key=f'delivery:{key}:{request.user.pk}'
    if cache.add(key,1,60):
        return False
    try: return cache.incr(key)>count
    except ValueError: return False


@endpoint(['GET'])
def city_search(request):
    q=request.GET.get('q','').strip()
    if not 2<=len(q)<=100:
        raise InvalidInput('Введите название города (от 2 символов).')
    if limited(request,'cities'):
        return fail('Слишком много запросов.',429)
    try:
        return JsonResponse({'results':carriers.cities(q)})
    except carriers.CarrierError as exc:
        return fail(str(exc),503)


@endpoint(['GET'])
def point_search(request):
    city=request.GET.get('city_code','')
    if not city.isascii() or not city.isdigit() or len(city)>10:
        raise InvalidInput('Некорректный код города.')
    if limited(request,'points'):
        return fail('Слишком много запросов.',429)
    try: return JsonResponse({'results':carriers.points(city)})
    except carriers.CarrierError as exc: return fail(str(exc),503)


@endpoint(['POST'])
def checkout_estimate(request):
    data=body(request)
    provider,address=data.get('service'),data.get('delivery')
    if not isinstance(provider,str) or not isinstance(address,dict):
        raise InvalidInput('Выберите доставку.')
    address=clean(provider,address)
    if limited(request,'estimate',10):
        return fail('Слишком много расчётов.',429)
    from backend.orders.checkout import snapshot
    items,_,_=snapshot(Cart.objects.filter(user=request.user).first())
    try:
        p=carriers.package(items)
        return JsonResponse({'available':True,'package':p,**carriers.estimate(provider,address,p)})
    except carriers.CarrierError as exc:
        return JsonResponse({'available':False,'detail':str(exc)})


@endpoint(['POST'], admin=True)
def admin_shipment(request,order_uuid):
    order=get_object_or_404(Order,pk=order_uuid)
    data=body(request)
    action=data.get('action')
    try:
        if action=='estimate':
            p=carriers.validate_package(data.get('package') or shipping.order_package(order))
            return JsonResponse({'available':True,'package':p,**carriers.estimate(order.delivery_snapshot.get('service'),order.delivery_snapshot,p)})
        if action=='create':
            order=shipping.create_shipment(order_uuid,data.get('package'))
        elif action=='batch':
            if data.get('confirmed') is not True:
                raise InvalidInput('Подтвердите формирование партии.')
            order=shipping.create_post_batch(order_uuid,data.get('sending_date'))
        elif action=='refresh':
            order=shipping.refresh_order(order_uuid)
        elif action in ('attach','release'):
            if data.get('confirmed') is not True:
                raise InvalidInput('Подтвердите сверку в кабинете перевозчика.')
            external,number=data.get('external_id',''),data.get('tracking_number','')
            if not isinstance(external,str) or not isinstance(number,str) or len(external)>100 or len(number)>100:
                raise InvalidInput('Некорректный идентификатор.')
            order=shipping.reconcile(order_uuid,action,external.strip(),number.strip())
        elif action=='print':
            if order.delivery_snapshot.get('service')!='cdek' or not order.shipment.get('external_id'):
                raise carriers.CarrierError('Накладная доступна для зарегистрированного отправления СДЭК.')
            with transaction.atomic():
                order=Order.objects.select_for_update().get(pk=order_uuid)
                if order.shipment.get('test',False)!=(settings.CDEK_TEST_MODE=='1'):
                    raise carriers.CarrierError('Среда СДЭК изменилась.')
                print_id,_=carriers.cdek_document(order.shipment['external_id'],order.shipment.get('print_id'))
                order.shipment={**order.shipment,'print_id':print_id}
                order.save(update_fields=['shipment'])
        else:
            raise InvalidInput('Неизвестное действие доставки.')
    except carriers.CarrierError as exc:
        return fail(str(exc),409)
    from backend.orders.api import serialize
    return JsonResponse(serialize(order,detail=True,admin=True))


@endpoint(['GET'], admin=True)
def document(request,order_uuid):
    order=get_object_or_404(Order,pk=order_uuid)
    provider=order.delivery_snapshot.get('service')
    if not order.shipment.get('external_id') or (provider=='cdek' and not order.shipment.get('print_id')):
        return fail('Сначала оформите отправление и запросите накладную СДЭК.',409)
    try:
        if provider=='cdek':
            if order.shipment.get('test',False)!=(settings.CDEK_TEST_MODE=='1'):
                return fail('Среда СДЭК изменилась.',409)
            _,pdf=carriers.cdek_document(order.shipment['external_id'],order.shipment['print_id'])
        elif provider=='russian_post':
            pdf=carriers.post_document(order.shipment['external_id'])
        else:
            return fail('Неизвестный перевозчик.',409)
    except (carriers.CarrierError,ValueError):
        return fail('Документ пока недоступен.',409)
    if not pdf:
        return fail('Перевозчик ещё формирует накладную.',409)
    response=HttpResponse(pdf,content_type='application/pdf')
    response['Content-Disposition']='attachment; filename="shipment.pdf"'
    return response


@endpoint(['POST'])
def customer_tracking(request,order_uuid):
    order=get_object_or_404(Order,pk=order_uuid,user=request.user)
    if not order.tracking_number or order.status not in ('accepted','assembling','shipped'):
        return fail('Нет активного отправления.',409)
    if limited(request,'tracking',20):
        return fail('Слишком много запросов.',429)
    try:
        order=shipping.refresh_order(order.pk)
    except carriers.CarrierError as exc:
        return fail(str(exc),409)
    from backend.orders.api import serialize
    return JsonResponse(serialize(order,detail=True))
