"""Order-level shipment workflow, never create an external order twice on timeout."""
import logging
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from orders.models import Order, OrderStatusHistory
from . import carriers

logger=logging.getLogger(__name__)
TRACK_INTERVAL=timedelta(hours=4)
MANUAL_COOLDOWN=timedelta(minutes=5)


def shipment_locked(order):
    return order.shipment.get('state') in ('creating','unknown','registered')


def tracking_available(order):
    provider=order.delivery_snapshot.get('service')
    external=order.shipment.get('external_id','')
    if provider=='cdek' and external:
        return carriers.available('cdek') and order.shipment.get('test',False)==(settings.CDEK_TEST_MODE=='1')
    return carriers.available(provider,tracking=True) or bool(provider=='russian_post' and external and not order.tracking_number and carriers.available(provider))


def shipment_public(order, admin=False):
    s=order.shipment or {}
    data={'state':s.get('state','manual'),'tracking':s.get('tracking',{}),'checked_at':s.get('checked_at'),
          'provider':order.delivery_snapshot.get('service',''),
          'history':s.get('tracking_history',[]),'tracking_attempted_at':s.get('tracking_attempted_at'),
          'tracking_error':bool(s.get('tracking_error')),
          'can_refresh':order.status in ('accepted','assembling','shipped') and bool(order.tracking_number or (admin and s.get('external_id'))) and tracking_available(order)}
    if admin:
        data.update({'external_id':s.get('external_id',''),'package':s.get('package',{}),'error':s.get('error',''),
                     'print_id':s.get('print_id',''),'test':s.get('test',False),'batch_state':s.get('batch_state',''),'batch_name':s.get('batch_name',''),
                     'can_create':settings.DELIVERY_CREATE_ENABLED=='1' and carriers.available(data['provider'])})
    return data


def order_package(order):
    return carriers.package([{'package':i.package_snapshot,'quantity':i.quantity} for i in order.items.all()])


@transaction.atomic
def claim_creation(order_id,p):
    order=Order.objects.select_for_update().get(pk=order_id)
    provider=order.delivery_snapshot.get('service')
    if settings.DELIVERY_CREATE_ENABLED!='1' or not carriers.available(provider):
        raise carriers.CarrierError('Автоматическое создание отключено или API не настроен.')
    if order.status not in ('accepted','assembling') or order.payment_status!='paid':
        raise carriers.CarrierError('Создание отправления доступно после подтверждения оплаты, до отправки.')
    if shipment_locked(order) or order.tracking_number:
        raise carriers.CarrierError('Отправление уже оформлено или результат неизвестен. Проверьте кабинет перевозчика.')
    p=carriers.validate_package(p or order_package(order))
    if provider=='cdek' and (not settings.CDEK_ORIGIN_POINT or not settings.CDEK_ORIGIN_CITY_CODE.isdigit()):
        raise carriers.CarrierError('Настройте пункт и город отправителя СДЭК.')
    if provider=='russian_post' and not settings.POST_ORIGIN_INDEX.isdigit():
        raise carriers.CarrierError('Настройте индекс отправителя Почты России.')
    order.shipment={'state':'creating','package':p,'started_at':timezone.now().isoformat(),'test':provider=='cdek' and settings.CDEK_TEST_MODE=='1'}
    order.save(update_fields=['shipment','updated_at'])
    return order,p


def create_shipment(order_id,p):
    order,p=claim_creation(order_id,p)
    try:
        external,number=carriers.create(order,p)
        if not external or len(external)>100 or len(number)>100:
            raise carriers.CarrierError('Некорректный идентификатор перевозчика.')
    except Exception:
        # A timeout or crash may occur after the carrier accepted the order. Never retry a write automatically.
        with transaction.atomic():
            locked=Order.objects.select_for_update().get(pk=order_id)
            locked.shipment={**locked.shipment,'state':'unknown','error':'Результат неизвестен. Проверьте кабинет перевозчика, затем привяжите созданное отправление или подтвердите его отсутствие.'}
            locked.save(update_fields=['shipment','updated_at'])
        raise carriers.CarrierError('Результат создания неизвестен. Повторное создание заблокировано.') from None
    with transaction.atomic():
        locked=Order.objects.select_for_update().get(pk=order_id)
        locked.shipment={**locked.shipment,'state':'registered','external_id':external}
        locked.tracking_number=number
        locked.tracking_due=timezone.now()
        locked.save(update_fields=['shipment','tracking_number','tracking_due','updated_at'])
        if number:
            from notifications.service import notify_order
            notify_order(locked,'tracking')
        return locked


@transaction.atomic
def reconcile(order_id,action,external='',number=''):
    order=Order.objects.select_for_update().get(pk=order_id)
    if order.status in ('cancelled','delivered') or (order.status=='shipped' and action!='attach'):
        raise carriers.CarrierError('Заказ закрыт или уже передан в доставку.')
    state=order.shipment.get('state')
    if order.shipment.get('batch_state')=='creating':
        from django.utils.dateparse import parse_datetime
        started=parse_datetime(order.shipment.get('batch_started_at',''))
        if started and started>timezone.now()-timedelta(minutes=5):
            raise carriers.CarrierError('Формирование партии ещё выполняется.')
    if state=='creating':
        from django.utils.dateparse import parse_datetime
        started=parse_datetime(order.shipment.get('started_at',''))
        if started and started>timezone.now()-timedelta(minutes=5):
            raise carriers.CarrierError('Запрос создания ещё выполняется.')
    if not shipment_locked(order):
        raise carriers.CarrierError('Нет заблокированного отправления.')
    if action=='attach':
        if order.status=='shipped' and state!='registered':
            raise carriers.CarrierError('Сверка доступна только для зарегистрированного отправления.')
        if not external and not number:
            raise carriers.CarrierError('Введите ID отправления или трек-номер.')
        if order.delivery_snapshot.get('service')=='cdek' and external:
            from uuid import UUID
            try: external=str(UUID(external))
            except ValueError: raise carriers.CarrierError('ID СДЭК должен быть UUID.') from None
        if order.delivery_snapshot.get('service')=='russian_post' and external and not external.isdigit():
            raise carriers.CarrierError('ID Почты России должен быть числовым.')
        order.shipment={**order.shipment,'state':'registered' if external else 'manual','external_id':external,'error':''}
        if order.shipment.get('batch_state') in ('creating','unknown') and number:
            order.shipment['batch_state']='registered'
        order.tracking_number=number
        order.tracking_due=timezone.now()
    elif action=='release':
        order.shipment={}
        order.tracking_number=''
        order.tracking_due=None
    else:
        raise carriers.CarrierError('Неизвестное действие.')
    order.save(update_fields=['shipment','tracking_number','tracking_due','updated_at'])
    if action=='attach' and number:
        from notifications.service import notify_order
        notify_order(order,'tracking')
    return order


@transaction.atomic
def claim_tracking(order_id):
    order=Order.objects.select_for_update().get(pk=order_id)
    if order.status not in ('accepted','assembling','shipped') or not (order.tracking_number or order.shipment.get('external_id')):
        raise carriers.CarrierError('Нет активного отправления.')
    last=parse_datetime(order.shipment.get('tracking_attempted_at') or '')
    if last and last>timezone.now()-MANUAL_COOLDOWN:
        if order.shipment.get('tracking_error') or not order.shipment.get('checked_at'):
            raise carriers.CarrierError('Недавно запрошено обновление. Повторите через 5 минут.')
        return order,False
    order.shipment={**order.shipment,'tracking_attempted_at':timezone.now().isoformat()}
    order.tracking_due=timezone.now()+TRACK_INTERVAL
    order.save(update_fields=['shipment','tracking_due'])
    return order,True


def refresh_order(order_id):
    order=Order.objects.get(pk=order_id)
    provider=order.delivery_snapshot.get('service')
    external=order.shipment.get('external_id','')
    number=order.tracking_number
    if order.status not in ('accepted','assembling','shipped') or not (number or external):
        raise carriers.CarrierError('Нет активного отправления.')
    if external and provider=='cdek' and order.shipment.get('test',False)!=(settings.CDEK_TEST_MODE=='1'):
        raise carriers.CarrierError('Тестовое отправление нельзя проверять в production API.')
    if not tracking_available(order):
        raise carriers.CarrierError('Автоматическое отслеживание не настроено. Используйте ссылку перевозчика.')
    order,claimed=claim_tracking(order_id)
    if not claimed:
        return order
    provider=order.delivery_snapshot.get('service')
    external=order.shipment.get('external_id','')
    number=order.tracking_number
    if order.status not in ('accepted','assembling','shipped') or not (number or external):
        raise carriers.CarrierError('Нет активного отправления.')
    try:
        event,new_number=carriers.tracking(provider,external,number)
        event={k:str(event.get(k,'') or '')[:250] for k in ('code','label','date','location','source')} | {'delivered':event.get('delivered') is True}
        if not event['label'] or len(new_number)>100:
            raise carriers.CarrierError('Пустой статус перевозчика.')
    except Exception as exc:
        with transaction.atomic():
            locked=Order.objects.select_for_update().get(pk=order_id)
            if locked.shipment.get('external_id','')==external and locked.tracking_number==number:
                locked.shipment={**locked.shipment,'error':'Не удалось обновить статус перевозчика.','tracking_error':True}
                locked.tracking_due=timezone.now()+TRACK_INTERVAL
                locked.save(update_fields=['shipment','tracking_due'])
        if isinstance(exc,carriers.CarrierError):
            raise exc from None
        raise carriers.CarrierError('Не удалось обновить статус перевозчика.') from None
    with transaction.atomic():
        locked=Order.objects.select_for_update().get(pk=order_id)
        if locked.status not in ('accepted','assembling','shipped') or locked.shipment.get('external_id','')!=external or locked.tracking_number!=number:
            raise carriers.CarrierError('Отправление изменилось. Обновите страницу.')
        previous=locked.shipment.get('tracking',{})
        changed=event!=previous or new_number!=number
        history=list(locked.shipment.get('tracking_history',[]))
        if changed and event not in history:
            history.append(event)
        locked.shipment={**locked.shipment,'tracking':event,'tracking_history':history[-100:],'checked_at':timezone.now().isoformat(),'error':'','tracking_error':False}
        locked.tracking_number=new_number
        locked.tracking_due=timezone.now()+TRACK_INTERVAL
        fields=['shipment','tracking_number','tracking_due']
        if event['delivered'] and locked.status=='shipped' and not locked.shipment.get('test',False) and not (provider=='cdek' and settings.CDEK_TEST_MODE=='1' and event.get('source')!='cdek_public'):
            locked.status='delivered'
            locked.stock_reserved=False
            locked.tracking_due=None
            fields+=['status','stock_reserved']
            OrderStatusHistory.objects.create(order=locked,status='delivered')
            changed=True
        if changed:
            fields+=['updated_at']
        locked.save(update_fields=fields)
        if changed:
            from notifications.service import notify_order
            notify_order(locked,'delivery')
        return locked


def refresh_due():
    if settings.DELIVERY_TRACKING_ENABLED!='1':
        return
    # At most one shipment per worker cycle; configured APIs only.
    eligible=Q(pk__in=[])
    if carriers.available('cdek',tracking=True):
        eligible|=Q(delivery_snapshot__service='cdek')
    if carriers.available('russian_post',tracking=True):
        eligible|=Q(delivery_snapshot__service='russian_post')
    elif carriers.available('russian_post'):
        eligible|=Q(delivery_snapshot__service='russian_post',tracking_number='',shipment__state='registered')
    ids=Order.objects.filter(eligible,status__in=['accepted','assembling','shipped']).filter(Q(tracking_due__lte=timezone.now())|Q(tracking_due__isnull=True)).filter(Q(tracking_number__gt='')|Q(shipment__state='registered')).order_by('tracking_due','created_at').values_list('pk',flat=True)[:1]
    for pk in ids:
        try:
            refresh_order(pk)
        except carriers.CarrierError:
            Order.objects.filter(pk=pk).filter(Q(tracking_due__lte=timezone.now())|Q(tracking_due__isnull=True)).update(tracking_due=timezone.now()+TRACK_INTERVAL)
            logger.warning('Carrier tracking unavailable for order %s',pk)

@transaction.atomic
def claim_batch(order_id,sending_date):
    from datetime import date
    order=Order.objects.select_for_update().get(pk=order_id)
    if settings.DELIVERY_CREATE_ENABLED!='1' or not carriers.available('russian_post'):
        raise carriers.CarrierError('Создание отправлений отключено.')
    if order.delivery_snapshot.get('service')!='russian_post' or order.shipment.get('state')!='registered' or not order.shipment.get('external_id') or order.tracking_number:
        raise carriers.CarrierError('Нужен новый заказ Почты России без трек-номера.')
    if order.status not in ('accepted','assembling') or order.payment_status!='paid':
        raise carriers.CarrierError('Сначала подтвердите оплату.')
    if order.shipment.get('batch_state'):
        raise carriers.CarrierError('Партия уже сформирована или результат неизвестен. Сверьте кабинет Почты.')
    try:
        day=date.fromisoformat(sending_date)
    except (TypeError,ValueError):
        raise carriers.CarrierError('Укажите дату сдачи в формате ГГГГ-ММ-ДД.') from None
    if not timezone.localdate()<=day<=timezone.localdate()+timedelta(days=30):
        raise carriers.CarrierError('Дата сдачи должна быть в ближайшие 30 дней.')
    order.shipment={**order.shipment,'batch_state':'creating','batch_started_at':timezone.now().isoformat()}
    order.save(update_fields=['shipment','updated_at'])
    return order.shipment['external_id']


def create_post_batch(order_id,sending_date):
    external=claim_batch(order_id,sending_date)
    try:
        name=carriers.post_batch(external,sending_date)
    except Exception:
        with transaction.atomic():
            order=Order.objects.select_for_update().get(pk=order_id)
            order.shipment={**order.shipment,'batch_state':'unknown','error':'Результат формирования партии неизвестен. Сверьте кабинет Почты России.'}
            order.save(update_fields=['shipment','updated_at'])
        raise carriers.CarrierError('Результат формирования партии неизвестен. Повтор запрещён.') from None
    with transaction.atomic():
        order=Order.objects.select_for_update().get(pk=order_id)
        order.shipment={**order.shipment,'batch_state':'registered','batch_name':name,'error':''}
        order.tracking_due=timezone.now()
        order.save(update_fields=['shipment','tracking_due','updated_at'])
    # The barcode is assigned by the carrier, not manufactured by Selena.
    try:
        return refresh_order(order_id)
    except carriers.CarrierError:
        return Order.objects.get(pk=order_id)
