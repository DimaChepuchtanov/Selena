"""Server-only carrier adapters; no user-controlled hosts or automatic write retries."""
import json
import re
from decimal import Decimal, ROUND_CEILING
from urllib.parse import urlencode, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from xml.etree import ElementTree as ET  # nosec B405
from xml.sax.saxutils import escape

from django.conf import settings
from django.core.cache import cache


class CarrierError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, method='GET', data=None, headers=None, raw=False):
    headers = dict(headers or {})
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False).encode()
        headers.setdefault('Content-Type','application/json')
    try:
        req = Request(url, data=data, headers=headers, method=method)
        with build_opener(NoRedirect()).open(req, timeout=8) as response:  # nosec B310
            payload = response.read(8_000_001)
        if len(payload)>8_000_000:
            raise CarrierError('Слишком большой ответ перевозчика.')
        return payload if raw else json.loads(payload)
    except HTTPError as exc:
        raise CarrierError(f'Перевозчик вернул HTTP {exc.code}.') from None
    except (URLError, TimeoutError, ValueError, OSError):
        raise CarrierError('Сервис перевозчика недоступен. Повторите позже или оформите вручную.') from None


def cdek_base():
    return 'https://api.edu.cdek.ru/v2' if settings.CDEK_TEST_MODE=='1' else 'https://api.cdek.ru/v2'


def available(provider, tracking=False):
    if tracking and provider in ('cdek','russian_post') and settings.TRACK17_API_KEY.strip():
        return True
    if provider=='cdek':
        return bool(settings.CDEK_CLIENT_ID and settings.CDEK_CLIENT_SECRET)
    if provider=='russian_post':
        return bool(settings.POST_TRACKING_LOGIN and settings.POST_TRACKING_PASSWORD) if tracking else bool(settings.POST_TOKEN and settings.POST_USER_KEY)
    return False


def cdek(path, method='GET', data=None, params=None, raw=False):
    if not available('cdek'):
        raise CarrierError('API СДЭК не настроен.')
    base = cdek_base()
    # Include credential fingerprint in cache key; no raw credential stored in key.
    from hashlib import sha256
    key = 'cdek-token:'+sha256((base+settings.CDEK_CLIENT_ID+settings.CDEK_CLIENT_SECRET).encode()).hexdigest()
    token = cache.get(key)
    if not token:
        auth = request(base+'/oauth/token','POST',urlencode({'grant_type':'client_credentials','client_id':settings.CDEK_CLIENT_ID,'client_secret':settings.CDEK_CLIENT_SECRET}).encode(),{'Content-Type':'application/x-www-form-urlencoded'})
        if not isinstance(auth,dict) or not auth.get('access_token'):
            raise CarrierError('Не удалось авторизоваться в СДЭК.')
        token = auth['access_token']
        cache.set(key,token,max(1,min(3600,int(auth.get('expires_in',600))-30)))
    return request(base+path+('?' + urlencode(params) if params else ''),method,data,{'Authorization':'Bearer '+token},raw)


def post(path, method='GET', data=None, params=None, raw=False):
    if not available('russian_post'):
        raise CarrierError('API Почты России не настроен.')
    return request('https://otpravka-api.pochta.ru'+path+('?' + urlencode(params) if params else ''),method,data,
                   {'Authorization':'AccessToken '+settings.POST_TOKEN,'X-User-Authorization':'Basic '+settings.POST_USER_KEY},raw)


def package(items):
    # One estimated parcel: stack items by their height. Admin can override with measured parcel.
    if not items:
        raise CarrierError('Нет товаров для расчёта.')
    if any(not all(type(i['package'].get(k)) is int and i['package'][k]>0 for k in ('weight_g','length_cm','width_cm','height_cm')) for i in items):
        raise CarrierError('У части товаров не указаны вес и габариты. Стоимость согласует администратор.')
    result={'weight':sum(i['package']['weight_g']*i['quantity'] for i in items),
            'length':max(i['package']['length_cm'] for i in items),'width':max(i['package']['width_cm'] for i in items),
            'height':sum(i['package']['height_cm']*i['quantity'] for i in items)}
    validate_package(result)
    return result


def validate_package(p):
    if not isinstance(p,dict) or set(p)!={'weight','length','width','height'} or any(type(v) is not int or not 1<=v<=(30000 if k=='weight' else 200) for k,v in p.items()):
        raise CarrierError('Укажите вес 1–30000 г и каждую сторону 1–200 см; крупные заказы оформляются вручную.')
    return p


def cities(query):
    rows=cdek('/location/cities',params={'city':query,'country_codes':'RU','size':20})
    if not isinstance(rows,list):
        raise CarrierError('Не удалось получить список городов.')
    return [{'code':str(x['code']),'city':x.get('city',''),'region':x.get('region','')} for x in rows if isinstance(x,dict) and x.get('code')][:20]


def points(code):
    rows=cdek('/deliverypoints',params={'city_code':code,'type':'PVZ','is_handout':'true'})
    if not isinstance(rows,list):
        raise CarrierError('Не удалось получить список ПВЗ.')
    return [{'code':x['code'],'name':x.get('name',''),'address':x.get('location',{}).get('address_full') or x.get('location',{}).get('address','')} for x in rows if isinstance(x,dict) and x.get('code')][:250]


def cdek_destination(address):
    if address.get('city_code') and str(address['city_code']).isdigit():
        return int(address['city_code'])
    rows=cities(address.get('city',''))
    matches=[x for x in rows if x['city'].casefold()==address.get('city','').casefold() and (not address.get('region') or x['region'].casefold()==address['region'].casefold())]
    if len(matches)!=1:
        raise CarrierError('Выберите город из справочника СДЭК.')
    return int(matches[0]['code'])


def tariff(address):
    return int(settings.CDEK_TARIFF_POINT if address.get('mode')=='point' else settings.CDEK_TARIFF_COURIER)


def estimate(provider,address,p):
    validate_package(p)
    try:
        if provider=='cdek':
            if not settings.CDEK_ORIGIN_CITY_CODE.isdigit():
                raise CarrierError('Не указан город отправления СДЭК.')
            row=cdek('/calculator/tariff','POST',{'type':1,'currency':1,'tariff_code':tariff(address),
                     'from_location':{'code':int(settings.CDEK_ORIGIN_CITY_CODE)},'to_location':{'code':cdek_destination(address)},'packages':[p]})
            amount=Decimal(str(row.get('total_sum',row.get('delivery_sum'))))
            if not amount.is_finite() or not 0<=amount<=10000000:
                raise CarrierError('Некорректная стоимость доставки.')
            return {'cost':int(amount.to_integral_value(rounding=ROUND_CEILING)),'days_min':row.get('period_min'),'days_max':row.get('period_max'),'source':'cdek','test':settings.CDEK_TEST_MODE=='1'}
        if not re.fullmatch(r'[0-9]{6}',settings.POST_ORIGIN_INDEX):
            raise CarrierError('Не указан индекс отправления Почты России.')
        row=post('/1.0/tariff','POST',{'index-from':int(settings.POST_ORIGIN_INDEX),'index-to':int(address['index']),
                  'mail-type':settings.POST_MAIL_TYPE,'mail-category':settings.POST_MAIL_CATEGORY,'mass':p['weight'],
                  'dimension':{k:p[k] for k in ('length','width','height')},'payment-method':'CASHLESS'})
        # API returns the rate and VAT separately, in kopecks.
        amount=Decimal(str(row['total-rate'])) + Decimal(str(row.get('total-vat',0)))
        if not amount.is_finite() or not 0<=amount<=1000000000:
            raise CarrierError('Некорректная стоимость доставки.')
        days=row.get('delivery-time') or {}
        return {'cost':int((amount/100).to_integral_value(rounding=ROUND_CEILING)),'days_min':days.get('min-days'),'days_max':days.get('max-days'),'source':'russian_post','test':False}
    except (KeyError,ValueError,TypeError,ArithmeticError,AttributeError):
        raise CarrierError('Перевозчик не вернул корректный тариф.') from None


def create(order,p):
    provider=order.delivery_snapshot['service']
    a=order.delivery_snapshot
    validate_package(p)
    if provider=='cdek':
        if not settings.CDEK_ORIGIN_POINT or not settings.CDEK_ORIGIN_CITY_CODE.isdigit():
            raise CarrierError('Не настроен ПВЗ отправителя СДЭК.')
        data={'type':1,'number':order.number,'tariff_code':tariff(a),'shipment_point':settings.CDEK_ORIGIN_POINT,
              'recipient':{'name':a['fio'],'phones':[{'number':a['phone']}]},
              'packages':[{'number':order.number,'weight':p['weight'],'length':p['length'],'width':p['width'],'height':p['height'],
                           'items':[{'name':i.product_name[:200],'ware_key':str(i.product_id or i.pk),'payment':{'value':0},'cost':i.unit_price,'weight':i.package_snapshot.get('weight_g') or max(1,p['weight']//sum(x.quantity for x in order.items.all())),'amount':i.quantity} for i in order.items.all()]}]}
        if a.get('mode')=='point':
            if not any(x['code']==a['delivery_point'] for x in points(cdek_destination(a))):
                raise CarrierError('ПВЗ не найден в выбранном городе.')
            data['delivery_point']=a['delivery_point']
        else:
            data['to_location']={'code':cdek_destination(a),'address':a['address']}
        result=cdek('/orders','POST',data)
        external=result.get('entity',{}).get('uuid')
        if not external:
            raise CarrierError('СДЭК не вернул идентификатор. Проверьте личный кабинет перевозчика.')
        return str(external),str(result.get('entity',{}).get('cdek_number') or '')
    if settings.POST_MAIL_CATEGORY not in ('ORDINARY','SIMPLE'):
        raise CarrierError('Допускается только отправление без наложенного платежа.')
    data={'order-num':order.number,'address-type-to':'DEFAULT','recipient-name':a['fio'],'index-to':int(a['index']),
          'region-to':a.get('region',''),'place-to':a['place'],'street-to':a['street'],'house-to':a['house'],
          'tel-address':int(re.sub(r'[^0-9]','',a['phone'])),'mail-type':settings.POST_MAIL_TYPE,
          'mail-category':settings.POST_MAIL_CATEGORY,'mass':p['weight'],'payment-method':'CASHLESS',
          'dimension':{k:p[k] for k in ('length','width','height')}}
    for k in ('corpus','building','room'):
        if a.get(k): data[k+'-to']=a[k]
    result=post('/1.0/user/backlog','PUT',[data])
    ids=result.get('result-ids') or []
    if not ids or result.get('errors'):
        raise CarrierError('Почта России не подтвердила создание. Проверьте личный кабинет перевозчика.')
    return str(ids[0]),''


def postal_tracking(number):
    ns='http://russianpost.org/operationhistory/data'
    soap=f'''<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" xmlns:oper="http://russianpost.org/operationhistory" xmlns:data="{ns}" xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"><soap:Header/><soap:Body><oper:getOperationHistory><data:OperationHistoryRequest><data:Barcode>{escape(number)}</data:Barcode><data:MessageType>0</data:MessageType><data:Language>RUS</data:Language></data:OperationHistoryRequest><data:AuthorizationHeader soapenv:mustUnderstand="1"><data:login>{escape(settings.POST_TRACKING_LOGIN)}</data:login><data:password>{escape(settings.POST_TRACKING_PASSWORD)}</data:password></data:AuthorizationHeader></oper:getOperationHistory></soap:Body></soap:Envelope>'''
    raw=request('https://tracking.russianpost.ru/rtm34','POST',soap.encode(),{'Content-Type':'application/soap+xml; charset=utf-8'},True)
    if b'\x00' in raw or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise CarrierError('Некорректный XML.')
    try:
        root=ET.fromstring(raw)  # nosec B314
        records=root.findall('.//{*}historyRecord')
        if not records: raise CarrierError('События отслеживания пока отсутствуют.')
        r=max(records,key=lambda item:item.findtext('.//{*}OperDate',''))
        code=r.findtext('.//{*}OperType/{*}Id','')
        label=r.findtext('.//{*}OperType/{*}Name','')
        attr=r.findtext('.//{*}OperAttr/{*}Name','')
        date=r.findtext('.//{*}OperDate','')
        city=r.findtext('.//{*}OperationAddress/{*}Description','')
        return {'code':code,'label':' / '.join(x for x in (label,attr) if x),'date':date,'location':city,'delivered':code=='2'},number
    except ET.ParseError:
        raise CarrierError('Некорректный ответ отслеживания.') from None


def tracking(provider,external_id,number):
    # Prefer the aggregator for manually entered real tracking numbers.
    # Registered contract shipments retain their official provider API.
    if number and settings.TRACK17_API_KEY.strip() and (not external_id or not available(provider)):
        from .tracking17 import lookup
        return lookup(provider,number),number
    if provider=='cdek':
        result=cdek('/orders/'+quote(external_id,safe='') if external_id else '/orders',params=None if external_id else {'cdek_number':number})
        entity=result.get('entity') or {}
        statuses=entity.get('statuses') or []
        if not statuses:
            raise CarrierError('СДЭК пока не вернул статус.')
        r=max(statuses,key=lambda x:x.get('date_time',''))
        code=r.get('code','')
        return {'code':code,'label':r.get('name') or code,'date':r.get('date_time',''),'location':r.get('city',''),'delivered':code=='DELIVERED'},str(entity.get('cdek_number') or number)
    if external_id and not number:
        try:
            row=post('/1.0/shipment/'+quote(external_id,safe=''))
        except CarrierError:
            row=post('/1.0/backlog/'+quote(external_id,safe=''))
        number=str(row.get('barcode') or row.get('bar-code') or '')
    if number and settings.TRACK17_API_KEY.strip() and not (settings.POST_TRACKING_LOGIN and settings.POST_TRACKING_PASSWORD):
        from .tracking17 import lookup
        return lookup(provider,number),number
    if number and not available('russian_post',tracking=True):
        return {'code':'NUMBER_ASSIGNED','label':'Присвоен трек-номер','date':'','location':'','delivered':False},number
    if not number:
        raise CarrierError('Нет трек-номера или доступа к API отслеживания Почты России.')
    return postal_tracking(number)

def cdek_document(external_id, print_id=None):
    from uuid import UUID
    if not print_id:
        result=cdek('/print/orders','POST',{'orders':[{'order_uuid':str(UUID(external_id))}],'copy_count':2})
        try: print_id=str(UUID(str(result.get('entity',{}).get('uuid'))))
        except (ValueError,TypeError,AttributeError): raise CarrierError('СДЭК не вернул номер задания печати.') from None
        return print_id,None
    print_id=str(UUID(print_id))
    row=cdek('/print/orders/'+print_id)
    statuses=row.get('entity',{}).get('statuses') or []
    if not any(s.get('code')=='READY' for s in statuses):
        return print_id,None
    content=cdek('/print/orders/'+print_id+'.pdf',raw=True)
    if not content.startswith(b'%PDF-'):
        raise CarrierError('Перевозчик не вернул PDF.')
    return print_id,content

def post_document(external_id):
    if not external_id.isdigit():
        raise CarrierError('Некорректный ID заказа Почты России.')
    # Backlog forms before batch formation; regular forms after batch formation.
    try:
        pdf=post('/1.0/forms/backlog/'+external_id+'/forms',raw=True)
    except CarrierError:
        pdf=post('/1.0/forms/'+external_id+'/forms',raw=True)
    if not pdf.startswith(b'%PDF-'):
        raise CarrierError('Почта России не вернула PDF.')
    return pdf

def post_batch(external_id,sending_date):
    if not external_id.isdigit():
        raise CarrierError('Некорректный ID заказа Почты России.')
    row=post('/1.0/user/shipment','POST',[int(external_id)],{'sending-date':sending_date,'use-online-balance':'false'})
    batches=row.get('batches') or []
    if len(batches)!=1 or row.get('errors') or not batches[0].get('batch-name'):
        raise CarrierError('Почта России не подтвердила партию.')
    return str(batches[0]['batch-name'])[:100]
