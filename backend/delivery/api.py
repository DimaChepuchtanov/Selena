import re

from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.http import JsonResponse

from backend.profile_.http import body, endpoint, InvalidInput
from .models import DeliveryAddress

COMMON = {'fio', 'phone', 'region'}
FIELDS = {
    'cdek': COMMON | {'email', 'country', 'city', 'postal_code', 'delivery_point', 'address', 'mode', 'city_code', 'point_address'},
    'russian_post': COMMON | {'index', 'place', 'street', 'house', 'corpus', 'building', 'room'},
}


def clean(service, data):
    if service not in FIELDS:
        raise InvalidInput('Неизвестная служба доставки.')
    if set(data) - FIELDS[service]:
        raise InvalidInput('Неизвестное поле доставки.')
    result = {}
    for k, v in data.items():
        if not isinstance(v, str) or len(v) > 250:
            raise InvalidInput('Некорректное поле: ' + k)
        result[k] = v.strip()
    required = {'fio', 'phone'}
    if service == 'cdek':
        mode = result.get('mode')
        if mode not in {'point', 'courier'}:
            raise InvalidInput('Выберите способ получения.')
        required |= {'city', 'delivery_point' if mode == 'point' else 'address'}
        result.pop('address' if mode == 'point' else 'delivery_point', None)
        if mode != 'point':
            result.pop('point_address', None)
        if result.get('city_code') and not re.fullmatch(r'[0-9]{1,10}',result['city_code']):
            raise InvalidInput('Некорректный код города.')
        if result.get('email'):
            try:
                validate_email(result['email'])
            except ValidationError:
                raise InvalidInput('Некорректная электронная почта.') from None
    else:
        required |= {'index', 'place', 'street', 'house'}
        if not re.fullmatch(r'[0-9]{6}', result.get('index', '')):
            raise InvalidInput('Почтовый индекс должен содержать 6 цифр.')
    if any(not result.get(k) for k in required):
        raise InvalidInput('Заполните обязательные поля.')
    digits = re.sub(r'[^0-9]', '', result['phone'])
    if not re.fullmatch(r'[+0-9 ()-]+', result['phone']) or not 10 <= len(digits) <= 15:
        raise InvalidInput('Некорректный номер телефона.')
    return result


@endpoint(['GET'])
def collection(request):
    return JsonResponse({x.service: x.data for x in DeliveryAddress.objects.filter(user=request.user)})


@endpoint(['PUT'])
def item(request, service):
    data = clean(service, body(request))
    row, _ = DeliveryAddress.objects.update_or_create(user=request.user, service=service, defaults={'data': data})
    return JsonResponse(row.data)
