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
from . import bot_ui

logger = logging.getLogger(__name__)

PROVIDERS = ('telegram', 'vk')
STATUS = dict(Order._meta.get_field('status').choices)
PAYMENT = {'legacy':'Не зарегистрирована', 'not_invoiced':'Не выставлена', 'awaiting':'Ожидается',
           'paid':'Оплачено', 'void':'Отменена', 'refund_pending':'Ожидается возврат', 'refunded':'Возвращено'}


def digest(value):
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def active_links(user):
    return MessengerLink.objects.filter(user=user, active=True)


def provider_enabled(provider):
    return provider in PROVIDERS and (provider != 'telegram' or settings.TELEGRAM_ENABLED)


def order_links(user):
    links=active_links(user)
    if not settings.TELEGRAM_ENABLED:
        return links.filter(provider='vk') if configured('vk') else links.none()
    return links


def configured(provider):
    if not provider_enabled(provider):
        return False
    if provider == 'telegram':
        username = settings.TELEGRAM_BOT_USERNAME.strip().lstrip('@')
        mode = settings.TELEGRAM_UPDATE_MODE
        return bool(settings.TELEGRAM_BOT_TOKEN.strip() and re.fullmatch(r'[A-Za-z0-9_]{5,32}', username) and
                    (mode == 'polling' or (mode == 'webhook' and settings.TELEGRAM_WEBHOOK_SECRET)))
    return bool(settings.VK_BOT_TOKEN and settings.VK_GROUP_ID and settings.VK_CALLBACK_SECRET and settings.VK_CALLBACK_CONFIRMATION)


def bot_url(provider):
    return ('https://t.me/' + settings.TELEGRAM_BOT_USERNAME.strip().lstrip('@') if provider == 'telegram'
            else 'https://vk.com/im?sel=-' + settings.VK_GROUP_ID)


def enqueue(provider, external_id, text, link=None, order=None, dedupe=None, secret=False, buttons=None):
    return BotMessage.objects.create(provider=provider, external_id=external_id, text=text[:3900],
                                     link=link, order=order, dedupe=dedupe, secret=secret, buttons=buttons or [],
                                     next_attempt=timezone.now())


def status_text(order):
    return bot_ui.format_order(order,detail=True)


def notify_order(order,event):
    invoice=event=='accepted' and bot_ui.invoice_current(order)
    text=bot_ui.format_order(order,event=event,invoice=invoice)
    if event=='created':
        for provider,external in [('telegram',settings.TELEGRAM_ADMIN_ID),('vk',settings.VK_ADMIN_ID)]:
            if provider_enabled(provider) and external.isascii() and external.isdigit():
                enqueue(provider,external,f'🛎 Новая заявка Selena\n\nЗаказ № {order.number}\nТовары: {bot_ui.money(order.total)}\n\nОткрыть админку: {settings.FRONTEND_ORIGIN}/manage/orders',dedupe=f'admin:{provider}:{order.pk}')
    for link in active_links(order.user):
        if not provider_enabled(link.provider):
            continue
        enqueue(link.provider,link.external_id,text,link=link,order=order,buttons=bot_ui.order_buttons(order),
                dedupe=f'order:{order.pk}:{event}:{order.updated_at.isoformat()}:{link.pk}')


def button_action(provider,external_id,action):
    """Resolve every button against the currently verified owner, not the sender's payload."""
    link=MessengerLink.objects.filter(provider=provider,external_id=external_id,active=True).first()
    if not link:
        enqueue(provider,external_id,bot_ui.UNLINKED)
        return
    kind,sep,value=action.partition(':')
    if not sep:
        return
    if kind in ('orders','history') and re.fullmatch(r'[0-9]{1,4}',value):
        reply,buttons=bot_ui.list_orders(link.user,kind,int(value))
        enqueue(provider,external_id,reply,link=link,buttons=buttons)
        return
    if kind not in ('detail','pay') or not re.fullmatch(r'[0-9a-f]{32}',value):
        return
    order=Order.objects.filter(user=link.user,pk=value).first()
    if not order:
        enqueue(provider,external_id,'Заказ не найден. Используйте /orders.',link=link)
        return
    invoice=kind=='pay' and bot_ui.invoice_current(order)
    reply=bot_ui.format_order(order,detail=not invoice,invoice=invoice)
    if kind=='pay' and not invoice:
        reply+='\n\nРеквизиты сейчас недоступны.'
    enqueue(provider,external_id,reply,link=link,order=order if invoice else None,
            buttons=bot_ui.detail_buttons(order),dedupe=f'query:accepted:{secrets.token_hex(16)}' if invoice else None)


def register_telegram_commands():
    return telegram_call('setMyCommands',{'commands':[{'command':name,'description':description} for name,description in bot_ui.COMMANDS]})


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
        enqueue(provider, external_id, bot_ui.UNLINKED)
        return
    invoice_order = None
    buttons=[]
    if command in ('/start','/help'):
        reply=bot_ui.HELP
        buttons=bot_ui.menu_buttons()
    elif command in ('/orders','/history'):
        reply,buttons=bot_ui.list_orders(link.user,command[1:],0)
    elif command in ('/status','/payment'):
        order=Order.objects.filter(user=link.user,number=arg.strip()).first()
        if not order:
            reply='Заказ не найден. Используйте /orders.'
        else:
            invoice=command=='/payment' and bot_ui.invoice_current(order)
            reply=bot_ui.format_order(order,detail=not invoice,invoice=invoice)
            buttons=bot_ui.detail_buttons(order)
            if invoice:
                invoice_order=order
            elif command=='/payment':
                reply+='\n\nРеквизиты сейчас недоступны.'
    elif command.startswith('/') and command!='/support':
        reply='Команда не найдена.\n\n'+bot_ui.HELP
        buttons=bot_ui.menu_buttons()
    else:
        content=arg.strip() if command=='/support' else text.strip()
        if not content:
            reply='💬 Напишите сообщение продавцу.'
        else:
            BotMessage.objects.create(link=link,provider=provider,external_id=external_id,text=content[:3900],
                                      direction='in',state='received',next_attempt=timezone.now())
            reply='✉️ Сообщение передано продавцу.\n\nОтвет придёт в этот чат.'
    enqueue(provider,external_id,reply,link=link,order=invoice_order,buttons=buttons,
            dedupe=f'query:accepted:{secrets.token_hex(16)}' if invoice_order else None)


def transport(message):
    if message.provider == 'telegram':
        if not settings.TELEGRAM_BOT_TOKEN:
            raise RuntimeError('Telegram not configured')
        data={'chat_id':message.external_id,'text':message.text}
        if message.buttons:
            data['reply_markup']={'inline_keyboard':[[{'text':b['label'],'callback_data':b['action']} for b in row] for row in message.buttons]}
        telegram_call('sendMessage',data)
        return
    elif message.provider == 'vk':
        if not settings.VK_BOT_TOKEN:
            raise RuntimeError('VK not configured')
        url = 'https://api.vk.com/method/messages.send'
        data = {'user_id': message.external_id, 'message': message.text, 'random_id': message.pk % 2147483646 + 1,
                'access_token': settings.VK_BOT_TOKEN, 'v': '5.199'}
        if message.buttons:
            data['keyboard']=json.dumps({'inline':True,'buttons':[[{'action':{'type':'text','label':b['label'],'payload':json.dumps({'selena':b['action']},ensure_ascii=False)},'color':'secondary'} for b in row] for row in message.buttons]},ensure_ascii=False)
    else:
        raise RuntimeError('Unknown provider')
    # Only fixed HTTPS API hosts; never use a caller-supplied URL.
    req = Request(url, data=urlencode(data).encode(), method='POST')
    with urlopen(req, timeout=10) as response:  # nosec B310
        result = json.loads(response.read(65536))
    if (message.provider == 'telegram' and not result.get('ok')) or (message.provider == 'vk' and ('error' in result or 'response' not in result)):
        raise RuntimeError('Bot API rejected message')


@transaction.atomic
def discard_disabled_messages():
    # Do not replay old delivery/payment messages when Telegram is re-enabled.
    if not provider_enabled('telegram'):
        queued=BotMessage.objects.filter(provider='telegram',direction='out',state='queued')
        queued.filter(secret=True).update(state='skipped',text='[код удалён]')
        queued.filter(secret=False).update(state='skipped')


@transaction.atomic
def dispatch_one():
    message = BotMessage.objects.select_for_update(skip_locked=True).filter(
        state='queued', direction='out', next_attempt__lte=timezone.now()).order_by('id').first()
    if not message:
        return False
    invoice = message.order_id and ':accepted:' in (message.dedupe or '')
    invoice_current = not invoice or Order.objects.select_for_update().filter(pk=message.order_id, status='accepted', payment_status='awaiting', reserve_until__gt=timezone.now()).exists()
    if not provider_enabled(message.provider) or not invoice_current or not message.external_id.isascii() or not message.external_id.isdigit():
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
    if not provider_enabled('telegram'):
        raise RuntimeError('Telegram disabled')
    if method not in ('getMe', 'getWebhookInfo', 'getUpdates', 'sendMessage', 'setMyCommands', 'answerCallbackQuery'):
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
    callback=data.get('callback_query')
    if isinstance(callback,dict):
        sender=callback.get('from')
        message=callback.get('message')
        chat=message.get('chat') if isinstance(message,dict) else None
        action=callback.get('data')
        callback_id=callback.get('id')
        if not isinstance(sender,dict) or not isinstance(chat,dict):
            return True
        uid=sender.get('id')
        if type(uid) is not int or uid<=0 or sender.get('is_bot') or chat.get('type')!='private' or chat.get('id')!=uid:
            return True
        if isinstance(action,str) and len(action)<=64 and isinstance(callback_id,str) and 0<len(callback_id)<=128:
            _,created=BotEvent.objects.get_or_create(provider='telegram',event_id=str(data['update_id']))
            if created:
                button_action('telegram',str(uid),action)
            # Acknowledge after commit; Telegram may retry a previously handled update.
            def acknowledge():
                try:
                    telegram_call('answerCallbackQuery',{'callback_query_id':callback_id})
                except Exception as exc:
                    logger.warning('Telegram callback acknowledgement failed: %s',safe_error(exc))
            transaction.on_commit(acknowledge)
        return True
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
        params = {'timeout': 0, 'limit': 20, 'allowed_updates': ['message','callback_query']}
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
