"""Experimental public website integration; no cookies, phone, login or CAPTCHA bypass.

The carrier does not publish a stable contract for this route. Unknown shapes fail
closed, and the real response must be confirmed with a seller-owned shipment.
"""
import re
from datetime import datetime, timezone
from urllib.parse import urlencode
from delivery import carriers
from delivery.carriers import CarrierError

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


def parse(payload,number):
    if not isinstance(payload,dict) or payload.get('success') is False or payload.get('error') or payload.get('errors'):
        raise CarrierError('СДЭК не вернул доступные сведения об отправлении.')
    root=payload
    for key in ('data','result','entity'):
        child=root.get(key)
        if isinstance(child,dict):
            root=child
            break
    if root.get('error') or root.get('errors') or root.get('success') is False:
        raise CarrierError('СДЭК не вернул доступные сведения об отправлении.')
    returned=field(root,('track','trackNumber','trackingNumber','cdek_number','cdekNumber'))
    if returned and returned!=number:
        raise CarrierError('Ответ СДЭК относится к другому отправлению.')
    # Only recognized structured status arrays. Do not extract arbitrary text
    # from HTML, recipient information or unrecognized nested fields.
    rows=next((root[k] for k in ('statuses','history','trackingHistory','trackingEvents','events') if isinstance(root.get(k),list) and root[k]),None)
    if rows is None:
        raise CarrierError('Формат ответа сайта СДЭК не подтверждён или нет событий.')
    events=[]
    for row in rows:
        if not isinstance(row,dict):
            continue
        status=row.get('status')
        status=status if isinstance(status,dict) else {}
        code=field(row,('code','statusCode','status_code')) or field(status,('code',))
        label=field(row,('name','label','description','statusName','status_name')) or field(status,('name','label','description')) or field(row,('status',))
        date=field(row,('date_time','dateTime','date','timestamp','time'))
        when=parse_timestamp(date)
        city=field(row,('city','location','cityName','city_name'))
        if not city and isinstance(row.get('city'),dict):
            city=field(row['city'],('name',))
        if not label or not when:
            continue
        # Mark delivered only for an explicit delivery code, not substrings
        # such as "не вручено", "готов к выдаче" or "возвращено".
        event={'code':code,'label':label,'date':date,'location':city,
               'delivered':code.upper()=='DELIVERED','source':'cdek_public'}
        events.append((when,event))
    if not events:
        raise CarrierError('СДЭК не вернул распознаваемые события с датой.')
    events.sort(key=lambda item:item[0])
    return events[-1][1]


def lookup(number):
    if not re.fullmatch(r'[0-9]{5,20}',number):
        raise CarrierError('Некорректный трек-номер СДЭК.')
    url=URL+'?'+urlencode({'track':number,'locale':'ru','token':'','phone':''})
    payload=carriers.request(url,headers={'Accept':'application/json','User-Agent':'SelenaZnajy tracking/1.0'})
    return parse(payload,number)
