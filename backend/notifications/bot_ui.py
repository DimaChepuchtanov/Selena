"""Plain-text templates and provider-independent button descriptions."""
from django.utils import timezone

COMMANDS=[
    ('start','Главное меню'),('orders','Активные заказы'),('history','История заказов'),
    ('status','Статус заказа по номеру'),('payment','Реквизиты для оплаты'),
    ('support','Написать продавцу'),('link','Привязать личный кабинет'),('help','Помощь'),
]
STAGES={'pending':('📝','Новая заявка'), 'negotiating':('💬','Согласование заказа'),
        'accepted':('✅','Заказ подтверждён'),'assembling':('📦','Собираем заказ'),
        'shipped':('🚚','Заказ в доставке'),'delivered':('🎉','Заказ получен'),
        'cancelled':('❌','Заказ отменён')}
PAYMENT={'legacy':'Не зарегистрирована','not_invoiced':'Ожидает согласования','awaiting':'Ожидает оплаты',
         'paid':'Оплачено','void':'Отменена','refund_pending':'Ожидается возврат','refunded':'Возвращено'}
HEADLINES={'created':'✨ Заявка принята!','negotiating':'💬 Согласовываем ваш заказ',
           'accepted':'✅ Заказ подтверждён','paid':'💳 Оплата получена!',
           'assembling':'📦 Собираем ваш заказ','shipped':'🚚 Ваш заказ отправлен!',
           'tracking':'📍 Обновлён трек-номер','delivery':'📍 Новости доставки',
           'delivered':'🎉 Ваш заказ получен!','cancelled':'❌ Заказ отменён',
           'refunded':'💸 Возврат выполнен'}
HELP='✨ Selena Знаю\n\nВаш личный помощник по заказам.\n\n📦 /orders — активные заказы\n📜 /history — завершённые заказы\n🔎 /status НОМЕР — подробности\n💳 /payment НОМЕР — оплата\n💬 /support ТЕКСТ — сообщение продавцу\n🔗 /link КЛЮЧ — привязка аккаунта\n\nОбычные сообщения также передаются продавцу.'
UNLINKED='✨ Selena Знаю\n\nЧтобы посмотреть заказы, подключите аккаунт в личном кабинете магазина. Отправьте /link и одноразовый ключ.'

def money(value):
    return f'{value:,}'.replace(',',' ')+' ₽'

def short_number(order):
    return '…'+order.number[-8:] if len(order.number)>16 else order.number

def invoice_current(order):
    return order.status=='accepted' and order.payment_status=='awaiting' and order.reserve_until and order.reserve_until>timezone.now()

def button(label,action):
    return {'label':label,'action':action}

def menu_buttons():
    return [[button('📦 Мои заказы','orders:0'),button('📜 История','history:0')]]

def order_buttons(order):
    rows=[[button('Подробнее','detail:'+order.pk.hex)]]
    if invoice_current(order):
        rows.append([button('💳 Реквизиты','pay:'+order.pk.hex)])
    return rows

def detail_buttons(order):
    rows=[]
    if invoice_current(order):
        rows.append([button('💳 Реквизиты','pay:'+order.pk.hex)])
    return rows+menu_buttons()

def format_order(order,event=None,invoice=False,detail=False):
    icon,stage=STAGES.get(order.status,('📦','Заказ'))
    title=HEADLINES.get(event,icon+' '+stage)
    if event=='delivery' and order.status=='delivered':
        title=HEADLINES['delivered']
    if invoice:
        title='✅ Заказ подтверждён — к оплате' if event=='accepted' else '💳 Реквизиты для оплаты'
    lines=[title,'',f'Заказ № {order.number}',f'Статус: {stage}',f'Оплата: {PAYMENT.get(order.payment_status,"Уточняется")}']
    if detail or event=='created':
        items=list(order.items.all()[:9])
        if items:
            lines+=['','🛍 Состав заказа']+[f'• {i.product_name[:70]} × {i.quantity} — {money(i.unit_price*i.quantity)}' for i in items[:8]]
            if len(items)>8:
                lines.append('… Остальные позиции — в личном кабинете.')
    lines+=['','💰 Стоимость',f'Товары: {money(order.total)}']
    if order.shipping_cost is None:
        lines.append('Доставка: уточняется')
    else:
        lines.extend([f'Доставка: {money(order.shipping_cost)}',f'Итого: {money(order.total+order.shipping_cost)}'])
    d=order.delivery_snapshot
    provider={'cdek':'СДЭК','russian_post':'Почта России'}.get(d.get('service'))
    t=order.shipment.get('tracking',{})
    if provider or order.tracking_number or t.get('label'):
        lines+=['','📍 Доставка']
        if provider:
            lines.append(provider)
        city=d.get('city') or d.get('place')
        if city:
            lines.append(str(city)[:100])
        if detail or event=='created':
            address=', '.join(str(d[k])[:100] for k in ('index','street','house','corpus','building','room','delivery_point','point_address','address') if d.get(k))
            if address:
                lines.append(address[:320])
        if order.tracking_number:
            lines.append('Трек-номер: '+order.tracking_number)
        if t.get('label'):
            lines.append(str(t['label'])[:250])
        if t.get('location'):
            lines.append('Местоположение: '+str(t['location'])[:120])
    if order.reserve_until and order.payment_status in ('awaiting','not_invoiced'):
        lines+=['','⏳ Резерв до '+timezone.localtime(order.reserve_until).strftime('%d.%m.%Y, %H:%M %Z')]
    if invoice and invoice_current(order):
        lines+=['','Реквизиты:',order.payment_details,'Назначение: оплата заказа '+order.number,'','Оплата вне сайта. Не переводите деньги после истечения резерва.']
    elif event=='created':
        lines+=['','Спасибо за заказ! Мы согласуем доставку и пришлём реквизиты. Пока не переводите деньги.']
    elif event=='negotiating':
        lines+=['','Продавец уточняет детали доставки.']
    elif event=='paid':
        lines+=['','Спасибо! Начинаем подготовку к отправке.']
    elif event=='assembling':
        lines+=['','Готовим и упаковываем ваш заказ.']
    elif order.payment_status=='refund_pending':
        lines+=['','Администратор согласует возврат средств.']
    elif event=='refunded':
        lines+=['','Возврат отмечен продавцом как выполненный.']
    elif order.status=='delivered':
        lines+=['','Спасибо, что выбрали Selena Знаю!']
    return '\n'.join(lines)


def list_orders(user,scope,page):
    from orders.models import Order
    qs=Order.objects.filter(user=user).order_by('-created_at','pk')
    qs=qs.filter(status__in=['delivered','cancelled']) if scope=='history' else qs.exclude(status__in=['delivered','cancelled'])
    page=max(0,min(page,1000))
    orders=list(qs[page*5:page*5+6])
    if not orders:
        return ('📜 История заказов пока пуста.' if scope=='history' else '📦 Активных заказов пока нет.'), menu_buttons()
    lines=['📜 История заказов' if scope=='history' else '📦 Ваши активные заказы',f'Страница {page+1}','']
    rows=[]
    for i,order in enumerate(orders[:5],page*5+1):
        icon,stage=STAGES.get(order.status,('📦','Заказ'))
        amount=money(order.total+order.shipping_cost) if order.shipping_cost is not None else money(order.total)+' + доставка'
        lines.extend([f'{i}. {short_number(order)}',f'{icon} {stage} · {amount}',''])
        rows.append([button(f'Подробнее · {short_number(order)}','detail:'+order.pk.hex)])
    nav=[]
    if page:
        nav.append(button('← Назад',scope+':'+str(page-1)))
    if len(orders)>5:
        nav.append(button('Далее →',scope+':'+str(page+1)))
    if nav:
        rows.append(nav)
    # VK inline keyboard allows at most 6 rows; use 5 orders + optional navigation.
    return '\n'.join(lines).strip(),rows
