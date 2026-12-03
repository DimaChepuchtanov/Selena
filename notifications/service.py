"""Transactional bot outbox. Transport is isolated from checkout transactions."""
import hashlib
import hmac
import json
import secrets
import logging
import re
from datetime import timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from orders.models import MessengerLink, LinkChallenge, BotMessage, Order, BotEvent

logger = logging.getLogger(__name__)

PROVIDERS = ('telegram', 'vk')
STATUS = dict(Order._meta.get_field('status').choices)
PAYMENT = {'legacy':'Не зарегистрирована', 'not_invoiced':'Не выставлена', 'awaiting':'Ожидается',
           'paid':'Оплачено', 'void':'Отменена', 'refund_pending':'Ожидается возврат', 'refunded':'Возвращено'}


def digest(value):
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def active_links(user):
    return MessengerLink.objects.filter(user=user, active=True)


def configured(provider):
    if provider == 'telegram':
        username = settings.TELEGRAM_BOT_USERNAME.strip().lstrip('@')
        mode = settings.TELEGRAM_UPDATE_MODE
        return bool(settings.TELEGRAM_BOT_TOKEN.strip() and re.fullmatch(r'[A-Za-z0-9_]{5,32}', username) and
                    (mode == 'polling' or (mode == 'webhook' and settings.TELEGRAM_WEBHOOK_SECRET)))
    return bool(settings.VK_BOT_TOKEN and settings.VK_GROUP_ID and settings.VK_CALLBACK_SECRET and settings.VK_CALLBACK_CONFIRMATION)


def bot_url(provider):
    return ('https://t.me/' + settings.TELEGRAM_BOT_USERNAME.strip().lstrip('@') if provider == 'telegram'
            else 'https://vk.com/im?sel=-' + settings.VK_GROUP_ID)


def enqueue(provider, external_id, text, link=None, order=None, dedupe=None, secret=False):
    return BotMessage.objects.create(provider=provider, external_id=external_id, text=text[:3900],
                                     link=link, order=order, dedupe=dedupe, secret=secret,
                                     next_attempt=timezone.now())


def status_text(order):
    text = f'Заказ № {order.number}: {STATUS.get(order.status, order.status)}. Оплата: {PAYMENT.get(order.payment_status, order.payment_status)}.'
    if order.shipping_cost is not None:
        text += f' Стоимость товаров и доставки: {order.total + order.shipping_cost} ₽.'
    if order.tracking_number:
        text += f' Трек-номер: {order.tracking_number}.'
    if order.shipment.get('tracking',{}).get('label'):
        text += ' Доставка: ' + order.shipment['tracking']['label'] + '.'
    if order.reserve_until and order.payment_status in ('not_invoiced', 'awaiting'):
        text += ' Резерв до ' + timezone.localtime(order.reserve_until).strftime('%d.%m.%Y %H:%M %Z') + '.'
    return text


def notify_order(order, event):
    if event == 'created':
        items = list(order.items.all())
        lines = '\n'.join(f'{x.product_name[:80]} × {x.quantity} — {x.unit_price*x.quantity} ₽' for x in items[:12])
        if len(items) > 12:
            lines += f'\nЕщё позиций: {len(items)-12}. Полный состав в личном кабинете.'
        delivery = order.delivery_snapshot
        address = ', '.join(str(delivery.get(k, ''))[:180] for k in ('city','place','index','street','house','corpus','building','room','delivery_point','point_address','address') if delivery.get(k))
        text = (f'Заявка № {order.number} получена.\n{lines}\nСтоимость товаров: {order.total} ₽.\n'
                f'Получатель: {delivery.get("fio","")}\nДоставка: {delivery.get("service","")} {address}\n'
                'Администратор согласует доставку и подтвердит заказ. Не переводите деньги до подтверждения.')
    elif event == 'accepted' and order.payment_status == 'awaiting':
        text = (f'Заказ № {order.number} подтверждён.\nТовары: {order.total} ₽. Доставка: {order.shipping_cost} ₽.\n'
                f'К оплате: {order.total + order.shipping_cost} ₽.\n{order.payment_details}\n'
                f'Назначение: оплата заказа {order.number}.\n'
                'Оплата вне сайта. Не переводите после истечения резерва.\n' + status_text(order))
    else:
        text = status_text(order)
        if order.payment_status == 'refund_pending':
            text += ' Администратор согласует возврат средств.'
    if event == 'created':
        for provider, external in [('telegram', settings.TELEGRAM_ADMIN_ID), ('vk', settings.VK_ADMIN_ID)]:
            if external.isascii() and external.isdigit():
                enqueue(provider, external, f'Новая заявка № {order.number}. Откройте админку: {settings.FRONTEND_ORIGIN}/manage/orders', dedupe=f'admin:{provider}:{order.pk}')
    for link in active_links(order.user):
        enqueue(link.provider, link.external_id, text, link=link, order=order,
                dedupe=f'order:{order.pk}:{event}:{order.updated_at.isoformat()}:{link.pk}')


def inbound(provider, external_id, text):
    command, _, arg = text.strip().partition(' ')
    if provider == 'telegram' and command.startswith('/'):
        command = command.split('@', 1)[0]
    if command in ('/start', '/link') and arg:
        challenge = LinkChallenge.objects.select_for_update().filter(
            provider=provider, token_hash=digest(arg.strip()), expires_at__gt=timezone.now()).first()
        if challenge and challenge.external_id == external_id:
            enqueue(provider, external_id, 'Код уже запрошен. Проверьте предыдущее сообщение или создайте новый ключ на сайте.')
            return
        if challenge and not challenge.external_id:
            if MessengerLink.objects.filter(provider=provider, external_id=external_id, active=True).exclude(user=challenge.user).exists():
                enqueue(provider, external_id, 'Этот аккаунт уже подключён. Сначала отвяжите его в магазине.')
                return
            code = str(secrets.randbelow(1000000)).zfill(6)
            challenge.external_id = external_id
            challenge.code_hash = digest(challenge.token_hash + ':' + code)
            challenge.save(update_fields=['external_id', 'code_hash'])
            enqueue(provider, external_id, 'Код подтверждения Selena: ' + code + '. Введите его только в личном кабинете магазина.',
                    secret=True, dedupe=f'challenge:{challenge.pk}')
            return
        enqueue(provider, external_id, 'Ключ истёк или уже использован. Создайте новый в личном кабинете.')
        return
    link = MessengerLink.objects.filter(provider=provider, external_id=external_id, active=True).first()
    if not link:
        enqueue(provider, external_id, 'Подключите аккаунт в личном кабинете Selena. Отправьте /link и одноразовый ключ.')
        return
    invoice_order = None
    if command in ('/start', '/help'):
        reply = 'Команды: /orders — активные заказы, /status НОМЕР — статус, /payment НОМЕР — реквизиты, /support ТЕКСТ — продавцу. Обычные сообщения также передаются продавцу.'
    elif command == '/orders':
        orders = Order.objects.filter(user=link.user).exclude(status__in=['cancelled','delivered']).order_by('-created_at')[:12]
        reply = '\n'.join(status_text(o) for o in orders) or 'Активных заказов нет.'
    elif command in ('/status', '/payment'):
        order = Order.objects.filter(user=link.user, number=arg.strip()).first()
        if not order:
            reply = 'Заказ не найден. Используйте /orders.'
        else:
            reply = status_text(order)
            if command == '/payment' and order.payment_status == 'awaiting' and order.reserve_until and order.reserve_until > timezone.now():
                reply += '\n' + order.payment_details + '\nНазначение: оплата заказа ' + order.number
                invoice_order = order
    else:
        content = arg.strip() if command == '/support' else text.strip()
        if not content:
            reply = 'Напишите сообщение продавцу.'
        else:
            BotMessage.objects.create(link=link, provider=provider, external_id=external_id, text=content[:3900],
                                      direction='in', state='received', next_attempt=timezone.now())
            reply = 'Сообщение передано продавцу.'
    enqueue(provider, external_id, reply, link=link, order=invoice_order,
            dedupe=f'query:accepted:{secrets.token_hex(16)}' if invoice_order else None)


def transport(message):
    if message.provider == 'telegram':
        if not settings.TELEGRAM_BOT_TOKEN:
            raise RuntimeError('Telegram not configured')
        telegram_call('sendMessage', {'chat_id': message.external_id, 'text': message.text})
        return
    elif message.provider == 'vk':
        if not settings.VK_BOT_TOKEN:
            raise RuntimeError('VK not configured')
        url = 'https://api.vk.com/method/messages.send'
        data = {'user_id': message.external_id, 'message': message.text, 'random_id': message.pk % 2147483646 + 1,
                'access_token': settings.VK_BOT_TOKEN, 'v': '5.199'}
    else:
        raise RuntimeError('Unknown provider')
    # Only fixed HTTPS API hosts; never use a caller-supplied URL.
    req = Request(url, data=urlencode(data).encode(), method='POST')
    with urlopen(req, timeout=10) as response:  # nosec B310
        result = json.loads(response.read(65536))
    if (message.provider == 'telegram' and not result.get('ok')) or (message.provider == 'vk' and ('error' in result or 'response' not in result)):
        raise RuntimeError('Bot API rejected message')


@transaction.atomic
def dispatch_one():
    message = BotMessage.objects.select_for_update(skip_locked=True).filter(
        state='queued', direction='out', next_attempt__lte=timezone.now()).order_by('id').first()
    if not message:
        return False
    invoice = message.order_id and ':accepted:' in (message.dedupe or '')
    invoice_current = not invoice or Order.objects.select_for_update().filter(pk=message.order_id, status='accepted', payment_status='awaiting', reserve_until__gt=timezone.now()).exists()
    if not invoice_current or not message.external_id.isascii() or not message.external_id.isdigit():
        message.state = 'skipped'
    elif message.link_id and not MessengerLink.objects.select_for_update().filter(pk=message.link_id, active=True).exists():
        message.state = 'skipped'
    elif message.secret and not LinkChallenge.objects.filter(pk=message.dedupe.split(':')[1], expires_at__gt=timezone.now()).exists():
        message.state = 'skipped'
    else:
        try:
            transport(message)
            message.state = 'sent'
        except Exception as exc:
            # Never log exception text or request URL: these can contain credentials.
            logger.warning('Bot delivery failed: provider=%s message=%s reason=%s', message.provider, message.pk, safe_error(exc))
            message.attempts += 1
            message.state = 'failed' if message.attempts >= 10 else 'queued'
            message.next_attempt = timezone.now() + timedelta(seconds=min(3600, 10 * 2 ** message.attempts))
    if message.secret and message.state != 'queued':
        message.text = '[код удалён]'
    message.save(update_fields=['state','attempts','next_attempt','text'])
    return True

def safe_error(exc):
    if isinstance(exc, HTTPError):
        return 'HTTP ' + str(exc.code)
    if isinstance(exc, URLError):
        return 'network error'
    if isinstance(exc, TelegramError):
        return 'Telegram API ' + str(exc.code)
    return type(exc).__name__


class TelegramError(RuntimeError):
    def __init__(self, code):
        self.code = code if type(code) is int else 0
        super().__init__('Telegram API error')


def telegram_call(method, data=None):
    if method not in ('getMe', 'getWebhookInfo', 'getUpdates', 'sendMessage'):
        raise ValueError('Unsupported Telegram API method')
    url = 'https://api.telegram.org/bot' + settings.TELEGRAM_BOT_TOKEN.strip() + '/' + method
    req = Request(url, data=json.dumps(data or {}).encode(), headers={'Content-Type':'application/json'}, method='POST')
    with urlopen(req, timeout=10) as response:  # nosec B310
        result = json.loads(response.read(2097152))
    if not isinstance(result, dict) or not result.get('ok'):
        raise TelegramError(result.get('error_code') if isinstance(result, dict) else 0)
    return result['result']


@transaction.atomic
def process_telegram_update(data):
    if not isinstance(data, dict) or type(data.get('update_id')) is not int:
        return False
    message = data.get('message')
    if not isinstance(message, dict):
        return True
    sender, chat = message.get('from'), message.get('chat')
    if not isinstance(sender, dict) or not isinstance(chat, dict):
        return True
    external_id = sender.get('id')
    if type(external_id) is not int or external_id <= 0 or sender.get('is_bot') or chat.get('type') != 'private' or chat.get('id') != external_id:
        return True
    text = message.get('text')
    if isinstance(text, str) and 0 < len(text) <= 4096:
        _, created = BotEvent.objects.get_or_create(provider='telegram', event_id=str(data['update_id']))
        if created:
            inbound('telegram', str(external_id), text)
    return True


class TelegramPoller:
    """One worker, at-least-once input processing. No automatic webhook deletion."""
    def __init__(self):
        self.offset = None

    def poll(self):
        if settings.TELEGRAM_UPDATE_MODE != 'polling' or not configured('telegram'):
            return 0
        params = {'timeout': 0, 'limit': 20, 'allowed_updates': ['message']}
        if self.offset is not None:
            params['offset'] = self.offset
        updates = telegram_call('getUpdates', params)
        if not isinstance(updates, list):
            raise RuntimeError('Invalid updates response')
        count = 0
        for update in updates:
            if not process_telegram_update(update):
                raise RuntimeError('Invalid update ID')
            self.offset = update['update_id'] + 1
            count += 1
        return count
