"""Official Russian Post single-item tracking. No dispatch contract credentials."""
import re
from datetime import timedelta
from xml.etree import ElementTree as ET  # nosec B405
from xml.sax.saxutils import escape
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from backend.delivery import carriers
from backend.delivery.carriers import CarrierError
from backend.delivery.models import TrackingQuota


@transaction.atomic
def reserve_request():
    # Durable rolling 24-hour budget, shared by web and worker processes.
    # Leave headroom below the commonly reported free-account 100-request limit.
    TrackingQuota.objects.get_or_create(provider='russian_post')
    quota=TrackingQuota.objects.select_for_update().get(provider='russian_post')
    now=timezone.now()
    stamps=[s for s in quota.attempts if parse_datetime(s) and parse_datetime(s)>now-timedelta(hours=24)]
    if len(stamps)>=90:
        raise CarrierError('Дневной лимит отслеживания Почты России исчерпан. Повторите позднее.')
    quota.attempts=stamps+[now.isoformat()]
    quota.save(update_fields=['attempts'])


def lookup(number):
    if not re.fullmatch(r'(?:[0-9]{14}|[A-Z]{2}[0-9]{9}[A-Z]{2})', number):
        raise CarrierError('Некорректный трек-номер Почты России.')
    if not settings.POST_TRACKING_LOGIN or not settings.POST_TRACKING_PASSWORD:
        raise CarrierError('Настройте доступ к единичному трекингу Почты России.')
    reserve_request()
    ns='http://russianpost.org/operationhistory/data'
    soap=f'''<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" xmlns:oper="http://russianpost.org/operationhistory" xmlns:data="{ns}" ><soap:Header/><soap:Body><oper:getOperationHistory><data:OperationHistoryRequest><data:Barcode>{escape(number)}</data:Barcode><data:MessageType>0</data:MessageType><data:Language>RUS</data:Language></data:OperationHistoryRequest><data:AuthorizationHeader soap:mustUnderstand="1"><data:login>{escape(settings.POST_TRACKING_LOGIN)}</data:login><data:password>{escape(settings.POST_TRACKING_PASSWORD)}</data:password></data:AuthorizationHeader></oper:getOperationHistory></soap:Body></soap:Envelope>'''
    raw=carriers.request('https://tracking.russianpost.ru/rtm34','POST',soap.encode(),{'Content-Type':'application/soap+xml; charset=utf-8'},True)
    if b'\x00' in raw or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise CarrierError('Некорректный XML.')
    try:
        root=ET.fromstring(raw)  # nosec B314
        records=root.findall('.//{*}historyRecord')
        if not records: raise CarrierError('События отслеживания пока отсутствуют.')
        # Reject an explicit barcode mismatch and never expose recipient/sender fields.
        if any(r.findtext('.//{*}Barcode','') not in ('',number) for r in records):
            raise CarrierError('Ответ относится к другому отправлению.')
        r=max(records,key=lambda item:item.findtext('.//{*}OperDate',''))
        code=r.findtext('.//{*}OperType/{*}Id','')
        label=r.findtext('.//{*}OperType/{*}Name','')
        attr=r.findtext('.//{*}OperAttr/{*}Name','')
        date=r.findtext('.//{*}OperDate','')
        city=r.findtext('.//{*}OperationAddress/{*}Description','')
        return {'code':code,'label':' / '.join(x for x in (label,attr) if x),'date':date,'location':city,'delivered':code=='2','source':'russian_post'},number
    except ET.ParseError:
        raise CarrierError('Некорректный ответ отслеживания.') from None


