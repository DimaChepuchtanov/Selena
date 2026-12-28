"""Experimental public website integration; no cookies, phone, login or CAPTCHA bypass.

The carrier does not publish a stable contract for this route. Unknown shapes fail
closed, and the real response must be confirmed with a seller-owned shipment.
"""
import re
from datetime import datetime, timezone
from urllib.parse import urlencode
from backend.delivery import carriers
from backend.delivery.carriers import CarrierError

URL='https://www.cdek.ru/api-site/track/info/'


def field(row, keys):
    for k in keys:
        value=row.get(k)
        if isinstance(value,str) and value.strip():
            return value.strip()
    return ''


def parse_timestamp(value):
    if not value:
        return None
    try:
        dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:
        for fmt in ('%d.%m.%Y %H:%M:%S','%d.%m.%Y %H:%M','%d.%m.%Y'):
            try:
                dt=datetime.strptime(value,fmt)
                break
            except ValueError:
                continue
        else:
            return None
    # Naive site values have no published timezone. Do not invent a timezone
    # in output; use UTC solely as a deterministic ordering fallback.
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def status_event(row, current=False):
    if not isinstance(row,dict):
        return None
    status=row.get('status') or row.get('currentStatus') or row.get('current_status')
    nested=status if isinstance(status,dict) else {}
    code=field(row,('statusCode','status_code','code')) or field(nested,('code','statusCode','status_code'))
    label=field(nested,('name','label','description','title','statusName','status_name'))
    label=label or field(row,('statusName','status_name','statusText','status_text','statusLabel'))
    if not label and isinstance(status,str):
        label=status.strip()
    if not label and (not current or code):
        label=field(row,('name','label','description','title'))
    date=field(row,('date_time','dateTime','date','timestamp','time')) or field(nested,('date_time','dateTime','date','timestamp','time'))
    city=field(row,('city','location','cityName','city_name')) or field(nested,('city','location','cityName','city_name'))
    if not city and isinstance(row.get('city'),dict):
        city=field(row['city'],('name',))
    if not label:
        return None
    # A response code 200 means a successful lookup, not a delivered parcel.
    # Only an explicit carrier delivery code completes the shop order.
    return {'code':code,'label':label,'date':date,'location':city,
            'delivered':code.upper()=='DELIVERED','source':'cdek_public'}


def parse(payload,number):
    if not isinstance(payload,dict):
        raise CarrierError('Ошибка отслеживания СДЭК: некорректный ответ.')
    response_code=payload.get('code')
    if type(response_code) is not int or response_code!=200:
        if response_code==404:
            raise CarrierError('Ошибка отслеживания СДЭК: заказ не найден (404).')
        suffix=f' (код {response_code})' if type(response_code) is int and 100<=response_code<=599 else ''
        raise CarrierError('Ошибка отслеживания СДЭК'+suffix+'.')
    if payload.get('success') is False or payload.get('error') or payload.get('errors'):
        raise CarrierError('Ошибка отслеживания СДЭК: противоречивый ответ.')
    root=payload.get('data')
    if not isinstance(root,dict) or not root or root.get('error') or root.get('errors') or root.get('success') is False:
        raise CarrierError('Ошибка отслеживания СДЭК: отсутствуют данные отправления.')
    returned=field(root,('track','trackNumber','trackingNumber','cdek_number','cdekNumber'))
    if returned and returned!=number:
        raise CarrierError('Ответ СДЭК относится к другому отправлению.')
    # Prefer the current status in data, even when there is no timestamp
    # or history. Only use recognized status fields; never expose raw data.
    event=status_event(root,current=True)
    if event:
        return event
    rows=next((root[k] for k in ('statuses','history','trackingHistory','trackingEvents','events') if isinstance(root.get(k),list) and root[k]),None)
    events=[]
    for row in rows or []:
        event=status_event(row)
        when=parse_timestamp(event['date']) if event else None
        if when:
            events.append((when,event))
    if not events:
        raise CarrierError('Ошибка отслеживания СДЭК: код 200, но статус не распознан.')
    events.sort(key=lambda item:item[0])
    return events[-1][1]


def lookup(number):
    if not re.fullmatch(r'[0-9]{5,20}',number):
        raise CarrierError('Некорректный трек-номер СДЭК.')
    url=URL+'?'+urlencode({'track':number,'locale':'ru','token':'','phone':''})
    payload=carriers.request(url,headers={'Accept':'application/json','User-Agent':'SelenaZnajy tracking/1.0'})
    return parse(payload,number)
