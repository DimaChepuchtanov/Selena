"""Documented 17TRACK v2.4 integration, no scraping or carrier contracts."""
import re
from django.conf import settings
from django.core.cache import cache
from .carriers import request, CarrierError

BASE='https://api.17track.net/track/v2.4'
DIRECTORY='https://res.17track.net/asset/carrier/info/apicarrier.all.json'
LABELS={'NotFound':'Информация пока отсутствует','InfoReceived':'Данные об отправлении получены',
        'InTransit':'В пути','Expired':'Нет свежих данных','AvailableForPickup':'Ожидает получения',
        'OutForDelivery':'Передано курьеру','DeliveryFailure':'Неудачная попытка вручения',
        'Delivered':'Вручено','Exception':'Проблема с доставкой','Pending':'Ожидает обновления'}


def carrier_code(provider):
    if provider not in ('cdek','russian_post'):
        raise CarrierError('Неизвестный перевозчик.')
    explicit=settings.TRACK17_CDEK_CODE if provider=='cdek' else settings.TRACK17_POST_CODE
    if explicit:
        if explicit.isascii() and explicit.isdigit() and 0<int(explicit)<1000000000:
            return int(explicit)
        raise CarrierError('Некорректный код перевозчика 17TRACK.')
    key='track17-carrier:'+provider
    code=cache.get(key)
    if code:
        return code
    rows=request(DIRECTORY)
    if not isinstance(rows,list):
        raise CarrierError('Не удалось прочитать справочник перевозчиков 17TRACK.')
    names={'cdek','сдэк'} if provider=='cdek' else {'russian post','russia post','почта россии'}
    matches=[r['key'] for r in rows if isinstance(r,dict) and type(r.get('key')) is int and str(r.get('_name','')).split(' (')[0].strip().casefold() in names and r.get('_country_iso')=='RU']
    if len(set(matches))!=1:
        raise CarrierError('Укажите код перевозчика из справочника 17TRACK в настройках.')
    code=matches[0]
    cache.set(key,code,86400)
    return code


def call(method,number,code):
    if method not in ('gettrackinfo','register'):
        raise CarrierError('Некорректный метод отслеживания.')
    body={'number':number,'carrier':code}
    if method=='register':
        body['lang']='ru'
    result=request(BASE+'/'+method,'POST',[body],{'17token':settings.TRACK17_API_KEY.strip()})
    if not isinstance(result,dict) or result.get('code')!=0 or not isinstance(result.get('data'),dict):
        raise CarrierError('17TRACK не подтвердил запрос. Проверьте ключ и квоту.')
    return result['data']


def lookup(provider,number):
    if not settings.TRACK17_API_KEY.strip():
        raise CarrierError('Не настроен ключ 17TRACK.')
    if not re.fullmatch(r'[A-Za-z0-9-]{5,50}',number):
        raise CarrierError('Некорректный формат трек-номера.')
    code=carrier_code(provider)
    def accepted(data):
        return next((r for r in (data.get('accepted') or []) if str(r.get('number','')).upper()==number.upper() and r.get('carrier')==code),None)
    data=call('gettrackinfo',number,code)
    row=accepted(data)
    if not row:
        errors=[r.get('error',{}).get('code') for r in data.get('rejected',[]) if str(r.get('number','')).upper()==number.upper()]
        if -18019902 in errors:
            registered=call('register',number,code)
            if not accepted(registered):
                raise CarrierError('17TRACK не зарегистрировал трек. Проверьте номер и квоту.')
            return {'code':'Pending','label':LABELS['Pending'],'date':'','location':'','delivered':False,'source':'17track'}
        raise CarrierError('17TRACK пока не вернул статус. Проверьте номер и квоту.')
    info=row.get('track_info') or {}
    status=(info.get('latest_status') or {}).get('status') or 'Pending'
    latest=info.get('latest_event') or {}
    translation=latest.get('description_translation') or {}
    description=translation.get('description') if translation.get('lang')=='ru' else latest.get('description')
    location=latest.get('location') or ''
    if not isinstance(location,str):
        location=''
    return {'code':status,'label':LABELS.get(status,'Статус перевозчика')+(' · '+str(description) if description else ''),
            'date':latest.get('time_utc') or latest.get('time_iso') or '',
            'location':location,'delivered':status=='Delivered','source':'17track'}
