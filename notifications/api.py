import hmac
import json
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from orders.models import MessengerLink, LinkChallenge, BotMessage, BotEvent, SellerPayment, Order
from profile_.http import endpoint, body, fail, InvalidInput
from .service import PROVIDERS, active_links, configured, provider_enabled, bot_url, digest, enqueue, inbound, process_telegram_update, button_action
from . import bot_ui


@endpoint(['GET'])
def links(request):
    linked = {x.provider: x.external_id for x in active_links(request.user)}
    return JsonResponse({'results': [{'provider': p, 'configured': configured(p), 'external_id': linked.get(p),
                                      'url': bot_url(p) if configured(p) else '', 'mode': settings.TELEGRAM_UPDATE_MODE if p == 'telegram' else 'callback'} for p in PROVIDERS if provider_enabled(p)]})


@endpoint(['POST', 'DELETE'])
@transaction.atomic
def link_action(request, provider):
    if provider not in PROVIDERS:
        raise InvalidInput('Неизвестный мессенджер.')
    get_user_model().objects.select_for_update().get(pk=request.user.pk)
    if request.method == 'DELETE':
        if Order.objects.filter(user=request.user).exclude(status__in=['cancelled','delivered']).exists():
            return fail('Отвязка недоступна, пока есть активные заказы.', 409)
        if Order.objects.filter(user=request.user, payment_status='refund_pending').exists():
            return fail('Сначала завершите возврат.', 409)
        active_links(request.user).filter(provider=provider).update(active=False)
        LinkChallenge.objects.filter(user=request.user, provider=provider).delete()
        return JsonResponse({'ok': True})
    if not configured(provider):
        return fail('Мессенджер ещё не настроен.', 503)
    if active_links(request.user).filter(provider=provider).exists():
        return fail('Мессенджер уже подключён.', 409)
    data = body(request)
    action = data.get('action')
    if action == 'start':
        if LinkChallenge.objects.filter(user=request.user, provider=provider, expires_at__gt=timezone.now()+timedelta(minutes=9, seconds=30)).exists():
            return fail('Повторите через 30 секунд.', 429)
        LinkChallenge.objects.filter(user=request.user, provider=provider).delete()
        token = secrets.token_urlsafe(24)
        LinkChallenge.objects.create(user=request.user, provider=provider, token_hash=digest(token),
                                     expires_at=timezone.now()+timedelta(minutes=10))
        return JsonResponse({'token': token, 'url': bot_url(provider) + ('?start='+token if provider=='telegram' else ''),
                             'expires_in': 600})
    if action != 'verify':
        raise InvalidInput('Неизвестное действие.')
    token, code = data.get('token'), data.get('code')
    if not isinstance(token,str) or not isinstance(code,str) or len(token)>100 or len(code)!=6 or not code.isascii() or not code.isdigit():
        raise InvalidInput('Некорректный код.')
    challenge = LinkChallenge.objects.select_for_update().filter(user=request.user, provider=provider, token_hash=digest(token),
                                                                expires_at__gt=timezone.now()).first()
    if not challenge or challenge.attempts >= 5:
        return fail('Ключ истёк или исчерпаны попытки. Начните подключение заново.', 409)
    if not challenge.external_id:
        return fail('Бот ещё не получил команду привязки. Откройте бота и отправьте команду.', 409)
    challenge.attempts += 1
    challenge.save(update_fields=['attempts'])
    if not hmac.compare_digest(challenge.code_hash, digest(challenge.token_hash+':'+code)):
        return fail('Неверный код.', 400)
    try:
        with transaction.atomic():
            link = MessengerLink.objects.create(user=request.user, provider=provider, external_id=challenge.external_id)
    except IntegrityError:
        return fail('Аккаунт уже привязан.', 409)
    challenge.delete()
    enqueue(provider, link.external_id, '✨ Аккаунт Selena Знаю подтверждён!\n\nТеперь вы можете посмотреть заказы прямо в чате.', link=link, buttons=bot_ui.menu_buttons())
    return JsonResponse({'ok': True, 'external_id': link.external_id})


@csrf_exempt
@require_POST
@transaction.atomic
def webhook(request, provider):
    if provider not in PROVIDERS or not configured(provider):
        return fail('Мессенджер не настроен.', 404)
    if provider == 'telegram':
        secret = settings.TELEGRAM_WEBHOOK_SECRET
        supplied = request.headers.get('X-Telegram-Bot-Api-Secret-Token','')
        if settings.TELEGRAM_UPDATE_MODE != 'webhook' or not secret or not supplied.isascii() or not hmac.compare_digest(supplied, secret):
            return fail('Доступ запрещён.', 403)
    try:
        data = body(request)
    except InvalidInput:
        return fail('Некорректный запрос.')
    if provider == 'vk':
        if not isinstance(data.get('secret'), str) or not data['secret'].isascii() or not hmac.compare_digest(data['secret'], settings.VK_CALLBACK_SECRET) or str(data.get('group_id')) != settings.VK_GROUP_ID:
            return fail('Доступ запрещён.', 403)
        if data.get('type') == 'confirmation':
            return HttpResponse(settings.VK_CALLBACK_CONFIRMATION, content_type='text/plain')
        if data.get('type') != 'message_new':
            return HttpResponse('ok')
        obj = data.get('object')
        message = obj.get('message', {}) if isinstance(obj, dict) else {}
        if not isinstance(message, dict):
            return HttpResponse('ok')
        external_id = message.get('from_id')
        if type(external_id) is not int or external_id <= 0 or message.get('peer_id') != external_id:
            return HttpResponse('ok')
        event_id = str(data.get('event_id') or f'{external_id}:{message.get("id") or message.get("conversation_message_id")}')
    else:
        if not process_telegram_update(data):
            return fail('Нет идентификатора события.')
        return JsonResponse({'ok': True})
    text = message.get('text')
    payload=message.get('payload')
    if isinstance(payload,str) and len(payload)<=1024:
        try: payload=json.loads(payload)
        except ValueError: payload=None
    action=payload.get('selena') if isinstance(payload,dict) else None
    if isinstance(action,str) and 0<len(action)<=64 and len(event_id)<=100:
        _,created=BotEvent.objects.get_or_create(provider=provider,event_id=event_id)
        if created:
            button_action(provider,str(external_id),action)
        return HttpResponse('ok')
    if isinstance(text,str) and 0<len(text)<=4096 and len(event_id)<=100:
        _, created = BotEvent.objects.get_or_create(provider=provider, event_id=event_id)
        if created:
            inbound(provider, str(external_id), text)
    return HttpResponse('ok') if provider=='vk' else JsonResponse({'ok': True})


@endpoint(['GET','PUT'], admin=True)
def payment_settings(request):
    row, _ = SellerPayment.objects.get_or_create(pk=1)
    if request.method == 'PUT':
        text = body(request).get('details')
        if not isinstance(text,str) or not 1<=len(text.strip())<=1800:
            raise InvalidInput('Введите реквизиты (до 1800 символов).')
        row.details = text.strip()
        row.save(update_fields=['details'])
    return JsonResponse({'details': row.details})


@endpoint(['GET'], admin=True)
def conversations(request):
    rows = MessengerLink.objects.filter(active=True)
    if not provider_enabled('telegram'):
        rows = rows.exclude(provider='telegram')
    rows = rows.select_related('user').order_by('-id')[:500]
    return JsonResponse({'results': [{'id': x.pk, 'provider': x.provider, 'external_id': x.external_id,
                                      'customer': x.user.login} for x in rows]})


@endpoint(['GET','POST'], admin=True)
@transaction.atomic
def conversation(request, link_id):
    link = get_object_or_404(MessengerLink.objects.select_for_update(), pk=link_id, active=True)
    if request.method == 'POST':
        if not provider_enabled(link.provider):
            return fail('Канал временно отключён.', 409)
        text = body(request).get('text')
        if not isinstance(text,str) or not 1<=len(text.strip())<=3900:
            raise InvalidInput('Введите текст сообщения.')
        enqueue(link.provider, link.external_id, text.strip(), link=link)
    rows = BotMessage.objects.filter(link=link, secret=False).order_by('-id')[:100]
    return JsonResponse({'results': [{'id': x.pk, 'text': x.text, 'direction': x.direction, 'state': x.state,
                                      'created_at': x.created_at.isoformat()} for x in reversed(rows)]})
