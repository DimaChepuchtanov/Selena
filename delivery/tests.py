from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from catalog.models import ProductCard,ProductCatalog
from identity.models import Role
from orders.models import Order,OrderItem,MessengerLink,BotMessage,OrderStatusHistory
from orders.tests import add,payload,submit,DELIVERY
from . import carriers,shipping

P={'weight':400,'length':15,'width':10,'height':8}
ITEM={'weight_g':200,'length_cm':15,'width_cm':10,'height_cm':4}
EVENT={'code':'DELIVERED','label':'Вручено','date':'2026-12-03T12:00:00Z','location':'Пермь','delivered':True}


@override_settings(ORDER_CHECKOUT_ENABLED=True,CDEK_CLIENT_ID='test-id',CDEK_CLIENT_SECRET='test-secret',CDEK_TEST_MODE='0',
                   CDEK_ORIGIN_CITY_CODE='44',CDEK_ORIGIN_POINT='ORIGIN',DELIVERY_CREATE_ENABLED='1',DELIVERY_TRACKING_ENABLED='1')
class DeliveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user=get_user_model().objects.create_user(login='ship-buyer@example.com',password='test-password')
        cls.other=get_user_model().objects.create_user(login='ship-other@example.com',password='test-password')
        cls.admin=get_user_model().objects.create_user(login='ship-admin@example.com',password='test-password',role=Role.objects.get(role=Role.RoleChoices.ADMIN))
        cls.product=ProductCard.objects.create(name='Shipping deck',describe='',price=1000,stock=10,catalog=ProductCatalog.objects.get(code='cards'),is_published=True,**ITEM)
        MessengerLink.objects.create(user=cls.user,provider='telegram',external_id='789')
        cls.order=Order.objects.create(number='SHIP-1',user=cls.user,status='accepted',payment_status='paid',shipping_cost=350,total=2000,
                                       delivery_snapshot={'service':'cdek',**DELIVERY,'city_code':'44'})
        OrderItem.objects.create(order=cls.order,product=cls.product,product_name=cls.product.name,quantity=2,unit_price=1000,package_snapshot=ITEM)

    def setUp(self):
        self.client.force_login(self.user)
        self.ac=Client()
        self.ac.force_login(self.admin)
        self.url=f'/api/manage/orders/{self.order.pk}/shipment/'

    def post_action(self,action,**kwargs):
        return self.ac.post(self.url,{'action':action,**kwargs},content_type='application/json')

    def test_package_dimensions_and_checkout_snapshot(self):
        self.assertEqual(carriers.package([{'package':ITEM,'quantity':2}]),P)
        self.assertEqual(add(self.client,self.product,2).status_code,200)
        with patch('delivery.carriers.estimate',return_value={'cost':350,'source':'cdek','test':False}) as mock:
            result=self.client.post('/api/profile/delivery/estimate/',{'service':'cdek','delivery':DELIVERY},content_type='application/json')
            self.assertEqual(result.json()['cost'],350)
            self.assertEqual(mock.call_args.args[2],P)
        r=submit(self.client,payload(self.client))
        self.assertEqual(r.status_code,201,r.content)
        o=Order.objects.get(pk=r.json()['uuid'])
        self.assertEqual(o.items.get().package_snapshot,ITEM)
        self.product.weight_g=999
        self.product.save()
        self.assertEqual(shipping.order_package(o),P)
        self.assertIsNone(o.shipping_cost)

    def test_fallback_no_dimensions_and_api_failure(self):
        add(self.client,self.product)
        ProductCard.objects.filter(pk=self.product.pk).update(weight_g=0)
        r=self.client.post('/api/profile/delivery/estimate/',{'service':'cdek','delivery':DELIVERY},content_type='application/json')
        self.assertFalse(r.json()['available'])
        self.assertEqual(submit(self.client,payload(self.client)).status_code,201)
        with patch('delivery.carriers.cities',side_effect=carriers.CarrierError('offline')):
            self.assertEqual(self.client.get('/api/profile/delivery/cities/?q=Perm').status_code,503)

    def test_directory_auth_and_pvz(self):
        with patch('delivery.carriers.cities',return_value=[{'code':'44','city':'Perm','region':'Perm'}]):
            self.assertEqual(self.client.get('/api/profile/delivery/cities/?q=Perm').json()['results'][0]['code'],'44')
            self.assertEqual(Client().get('/api/profile/delivery/cities/?q=Perm').status_code,401)
        with patch('delivery.carriers.points',return_value=[{'code':'PER1','address':'address','name':'PVZ'}]):
            self.assertEqual(self.client.get('/api/profile/delivery/points/?city_code=44').json()['results'][0]['code'],'PER1')
        self.assertEqual(self.client.get('/api/profile/delivery/points/?city_code=bad').status_code,400)
        self.assertEqual(self.client.post(self.url,{'action':'create'},content_type='application/json').status_code,403)

    def test_create_is_paid_only_and_deduplicated(self):
        Order.objects.filter(pk=self.order.pk).update(payment_status='awaiting')
        with patch('delivery.carriers.create',return_value=('123','TRACK1')) as mock:
            self.assertEqual(self.post_action('create',package=P).status_code,409)
            mock.assert_not_called()
            Order.objects.filter(pk=self.order.pk).update(payment_status='paid')
            r=self.post_action('create',package=P)
            self.assertEqual(r.status_code,200,r.content)
            self.assertEqual(r.json()['tracking_number'],'TRACK1')
            self.assertEqual(self.post_action('create',package=P).status_code,409)
            mock.assert_called_once()
        self.assertEqual(self.ac.patch(f'/api/manage/orders/{self.order.pk}/',{'status':'cancelled'},content_type='application/json').status_code,409)
        self.assertEqual(BotMessage.objects.filter(order=self.order).count(),1)

    def test_ambiguous_creation_requires_manual_reconciliation(self):
        with patch('delivery.carriers.create',side_effect=TimeoutError) as mock:
            self.assertEqual(self.post_action('create',package=P).status_code,409)
            self.assertEqual(self.post_action('create',package=P).status_code,409)
            mock.assert_called_once()
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipment['state'],'unknown')
        self.assertEqual(self.post_action('release').status_code,400)
        self.assertEqual(self.post_action('release',confirmed=True).status_code,200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipment,{})

    def test_tracking_change_and_delivery_notification_once(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='TRACK1',shipment={'state':'manual'})
        with patch('delivery.carriers.tracking',return_value=(EVENT,'TRACK1')):
            r=self.post_action('refresh')
            self.assertEqual(r.status_code,200,r.content)
            self.assertEqual(r.json()['status'],'delivered')
            self.assertEqual(self.post_action('refresh').status_code,409)
        self.assertEqual(OrderStatusHistory.objects.filter(order=self.order,status='delivered').count(),1)
        self.assertEqual(BotMessage.objects.filter(order=self.order,text__contains='Вручено').count(),1)
        self.assertNotIn('external_id',self.client.get(f'/api/profile/orders/{self.order.pk}/').json()['shipment'])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(f'/api/profile/orders/{self.order.pk}/').status_code,404)

    def test_manual_tracking_and_worker_fallback(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='TRACK1',tracking_due=timezone.now()-timedelta(minutes=1))
        event={**EVENT,'code':'IN_TRANSIT','label':'В пути','delivered':False}
        with patch('delivery.carriers.tracking',return_value=(event,'TRACK1')):
            shipping.refresh_due()
            self.post_action('refresh')
        self.assertEqual(BotMessage.objects.filter(order=self.order).count(),1)
        current=Order.objects.get(pk=self.order.pk)
        current.shipment['tracking_attempted_at']=(timezone.now()-timedelta(minutes=6)).isoformat()
        current.save(update_fields=['shipment'])
        with patch('delivery.carriers.tracking',side_effect=carriers.CarrierError('offline')):
            self.assertEqual(self.post_action('refresh').status_code,409)
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipment['tracking']['label'],'В пути')
        self.assertEqual(self.order.status,'shipped')

    @override_settings(DELIVERY_CREATE_ENABLED='0')
    def test_creation_disabled_and_manual_tracking_preserved(self):
        with patch('delivery.carriers.create') as mock:
            self.assertEqual(self.post_action('create',package=P).status_code,409)
            mock.assert_not_called()
        r=self.ac.patch(f'/api/manage/orders/{self.order.pk}/',{'tracking_number':'MANUAL'},content_type='application/json')
        self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(r.json()['tracking_number'],'MANUAL')

    @override_settings(POST_TOKEN='token',POST_USER_KEY='key',POST_ORIGIN_INDEX='614000',POST_TRACKING_LOGIN='login',POST_TRACKING_PASSWORD='password')
    def test_post_adapter_tariff_and_create(self):
        address={'index':'101000','fio':'Test Buyer','phone':'+79001234567','place':'Moscow','street':'Main','house':'1','service':'russian_post'}
        with patch('delivery.carriers.post',return_value={'total-rate':30000,'total-vat':6000}) as mock:
            self.assertEqual(carriers.estimate('russian_post',address,P)['cost'],360)
            self.assertEqual(mock.call_args.args[0],'/1.0/tariff')
            self.assertEqual(mock.call_args.args[2]['index-from'],614000)
            self.assertEqual(mock.call_args.args[2]['index-to'],101000)
        self.order.delivery_snapshot=address
        with patch('delivery.carriers.post',return_value={'result-ids':[123]}) as mock:
            self.assertEqual(carriers.create(self.order,P),('123',''))
            self.assertEqual(mock.call_args.args[:2],('/1.0/user/backlog','PUT'))
            self.assertNotIn('payment',mock.call_args.args[2][0])

    def test_cdek_adapter_payload_and_estimate(self):
        with patch('delivery.carriers.cdek',return_value={'total_sum':351.25,'period_min':3,'period_max':5}):
            self.assertEqual(carriers.estimate('cdek',self.order.delivery_snapshot,P)['cost'],352)
        with patch('delivery.carriers.points',return_value=[{'code':'PER1'}]),patch('delivery.carriers.cdek',return_value={'entity':{'uuid':'123','cdek_number':'TRACK1'}}) as mock:
            self.assertEqual(carriers.create(self.order,P),('123','TRACK1'))
            data=mock.call_args.args[2]
            self.assertEqual(data['packages'][0]['items'][0]['payment']['value'],0)
            self.assertEqual(data['delivery_point'],'PER1')

    @override_settings(CDEK_TEST_MODE='1')
    def test_test_api_does_not_complete_live_order(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='TRACK1')
        with patch('delivery.carriers.tracking',return_value=(EVENT,'TRACK1')):
            self.assertEqual(self.post_action('refresh').json()['status'],'shipped')

    @override_settings(POST_TOKEN='test-token',POST_USER_KEY='test-key')
    def test_post_document_is_admin_only_and_pdf_validated(self):
        Order.objects.filter(pk=self.order.pk).update(delivery_snapshot={'service':'russian_post'},shipment={'state':'registered','external_id':'123'})
        url=self.url+'document/'
        with patch('delivery.carriers.post',return_value=b'%PDF-1.4 test') as mock:
            self.assertEqual(self.client.get(url).status_code,403)
            r=self.ac.get(url)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r['Content-Type'],'application/pdf')
            self.assertEqual(mock.call_args.args[0],'/1.0/forms/backlog/123/forms')
        with patch('delivery.carriers.post',return_value=b'<html>error</html>'):
            self.assertEqual(self.ac.get(url).status_code,409)

    @override_settings(POST_TRACKING_LOGIN='test-login',POST_TRACKING_PASSWORD='test-password')
    def test_postal_tracking_soap_parser(self):
        xml=b'<response><historyRecord><OperationParameters><OperType><Id>1</Id><Name>Accepted</Name></OperType><OperDate>2026-12-01T12:00:00</OperDate></OperationParameters></historyRecord><historyRecord><OperationParameters><OperType><Id>2</Id><Name>Delivered</Name></OperType><OperDate>2026-12-02T12:00:00</OperDate></OperationParameters><AddressParameters><OperationAddress><Description>Perm</Description></OperationAddress></AddressParameters></historyRecord></response>'
        with patch('delivery.carriers.request',return_value=xml) as mock:
            event,number=carriers.postal_tracking('12345678901234')
            self.assertTrue(event['delivered'])
            self.assertEqual(event['location'],'Perm')
            self.assertEqual(number,'12345678901234')
            self.assertEqual(mock.call_args.args[0],'https://tracking.russianpost.ru/rtm34')
        with patch('delivery.carriers.request',return_value=b'<!DOCTYPE x [<!ENTITY a "test">]><x>&a;</x>'):
            with self.assertRaises(carriers.CarrierError):
                carriers.postal_tracking('12345678901234')

    def test_postal_shipped_order_can_attach_missing_barcode(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',delivery_snapshot={'service':'russian_post'},shipment={'state':'registered','external_id':'123'})
        self.assertEqual(self.post_action('release',confirmed=True).status_code,409)
        r=self.post_action('attach',confirmed=True,external_id='123',tracking_number='12345678901234')
        self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(r.json()['tracking_number'],'12345678901234')

    @override_settings(POST_TOKEN='test-token',POST_USER_KEY='test-key',POST_ORIGIN_INDEX='614000')
    def test_post_batch_assigns_barcode_and_does_not_repeat(self):
        Order.objects.filter(pk=self.order.pk).update(delivery_snapshot={'service':'russian_post'},shipment={'state':'registered','external_id':'123'})
        day=timezone.localdate().isoformat()
        with patch('delivery.carriers.post_batch',return_value='batch-1') as mock,patch('delivery.carriers.tracking',return_value=({'code':'NUMBER_ASSIGNED','label':'Присвоен трек-номер','date':'','location':'','delivered':False},'12345678901234')):
            r=self.post_action('batch',confirmed=True,sending_date=day)
            self.assertEqual(r.status_code,200,r.content)
            self.assertEqual(r.json()['tracking_number'],'12345678901234')
            self.assertEqual(r.json()['shipment']['batch_name'],'batch-1')
            self.assertEqual(self.post_action('batch',confirmed=True,sending_date=day).status_code,409)
            mock.assert_called_once_with('123',day)

    @override_settings(POST_TOKEN='test-token',POST_USER_KEY='test-key')
    def test_post_batch_timeout_blocks_replay(self):
        Order.objects.filter(pk=self.order.pk).update(delivery_snapshot={'service':'russian_post'},shipment={'state':'registered','external_id':'123'})
        day=timezone.localdate().isoformat()
        with patch('delivery.carriers.post_batch',side_effect=TimeoutError) as mock:
            self.assertEqual(self.post_action('batch',confirmed=True,sending_date=day).status_code,409)
            self.assertEqual(self.post_action('batch',confirmed=True,sending_date=day).status_code,409)
            mock.assert_called_once()
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipment['batch_state'],'unknown')


    @override_settings(CDEK_PUBLIC_TRACKING_ENABLED='1',CDEK_CLIENT_ID='',CDEK_CLIENT_SECRET='',CDEK_TEST_MODE='1')
    def test_no_contract_customer_and_admin_share_cooldown(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='1234567890',shipment={'state':'manual'})
        url=f'/api/profile/orders/{self.order.pk}/tracking/'
        event={**EVENT,'delivered':False,'label':'В пути','code':'IN_TRANSIT','source':'cdek_public'}
        with patch('delivery.providers.cdek.lookup',return_value=event) as mock:
            self.assertEqual(Client().post(url).status_code,401)
            self.client.force_login(self.other)
            self.assertEqual(self.client.post(url).status_code,404)
            self.client.force_login(self.user)
            r=self.client.post(url)
            self.assertEqual(r.status_code,200,r.content)
            self.assertEqual(r.json()['shipment']['tracking']['label'],'В пути')
            self.assertEqual(len(r.json()['shipment']['history']),1)
            self.assertEqual(self.post_action('refresh').status_code,200)
            mock.assert_called_once_with('1234567890')
        self.order.refresh_from_db()
        self.assertGreater(self.order.tracking_due,timezone.now()+timedelta(hours=3,minutes=59))
        self.assertLessEqual(self.order.tracking_due,timezone.now()+timedelta(hours=4))

    @override_settings(CDEK_PUBLIC_TRACKING_ENABLED='1',CDEK_CLIENT_ID='',CDEK_CLIENT_SECRET='',CDEK_TEST_MODE='1')
    def test_public_cdek_request_and_parsing(self):
        # Synthetic candidate shape; not an assertion about the live endpoint contract.
        payload={'success':True,'code':200,'data':{'track':'1234567890','statuses':[{'code':'DELIVERED','name':'Вручено','dateTime':'2026-12-03T12:00:00+03:00','city':'Пермь'},{'code':'IN_TRANSIT','name':'В пути','dateTime':'2026-12-01T12:00:00+03:00'}]}}
        with patch('delivery.carriers.request',return_value=payload) as mock:
            event,number=carriers.tracking('cdek','','1234567890')
            self.assertTrue(event['delivered'])
            self.assertEqual(event['source'],'cdek_public')
            self.assertEqual(number,'1234567890')
            self.assertEqual(mock.call_args.args[0],'https://www.cdek.ru/api-site/track/info/?track=1234567890&locale=ru&token=&phone=')
        from delivery.providers.cdek import parse
        for invalid in ({'error':'authorization required'}, {'code':200,'data':{'track':'99999','statuses':payload['data']['statuses']}}, {'code':200,'data':{'unknown':True}}):
            with self.assertRaises(carriers.CarrierError):
                parse(invalid,'1234567890')

    @override_settings(CDEK_PUBLIC_TRACKING_ENABLED='1',CDEK_CLIENT_ID='',CDEK_CLIENT_SECRET='',CDEK_TEST_MODE='1')
    def test_public_cdek_real_manual_delivery_with_default_test_mode(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='1234567890',shipment={'state':'manual'})
        with patch('delivery.providers.cdek.lookup',return_value={**EVENT,'source':'cdek_public'}):
            r=self.client.post(f'/api/profile/orders/{self.order.pk}/tracking/')
            self.assertEqual(r.status_code,200,r.content)
            self.assertEqual(r.json()['status'],'delivered')
        self.order.refresh_from_db()
        self.assertIsNone(self.order.tracking_due)

    @override_settings(POST_TRACKING_LOGIN='tracking-login',POST_TRACKING_PASSWORD='tracking-password')
    def test_postal_shared_rolling_quota(self):
        from delivery.models import TrackingQuota
        from delivery.providers.russian_post import reserve_request
        TrackingQuota.objects.create(provider='russian_post',attempts=[timezone.now().isoformat()]*90)
        with patch('delivery.carriers.request') as mock:
            with self.assertRaises(carriers.CarrierError):
                carriers.postal_tracking('12345678901234')
            mock.assert_not_called()
        TrackingQuota.objects.filter(provider='russian_post').update(attempts=[(timezone.now()-timedelta(hours=25)).isoformat()]*90)
        reserve_request()
        self.assertEqual(len(TrackingQuota.objects.get(provider='russian_post').attempts),1)

    @override_settings(CDEK_PUBLIC_TRACKING_ENABLED='0',CDEK_CLIENT_ID='',CDEK_CLIENT_SECRET='')
    def test_public_cdek_disabled_no_external_request(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='1234567890',shipment={'state':'manual'})
        with patch('delivery.carriers.request') as mock:
            self.assertEqual(self.post_action('refresh').status_code,409)
            mock.assert_not_called()

    def test_public_cdek_response_code_and_current_status(self):
        from delivery.providers.cdek import parse
        number='1234567890'
        not_found={'success':False,'code':404,'error':[{'message':'Заказ не найден','code':'cant_determine_order'}],'data':None}
        with self.assertRaisesMessage(carriers.CarrierError,'заказ не найден (404)'):
            parse(not_found,number)
        for code in (201,400,403,429,500,None,'200',True):
            with self.subTest(code=code), self.assertRaises(carriers.CarrierError):
                parse({'code':code,'data':{'status':'В пути'}},number)
        for data in (None,{}, {'unknown':True}, {'fio':'Получатель','address':'Адрес'}):
            with self.subTest(data=data), self.assertRaises(carriers.CarrierError):
                parse({'code':200,'data':data},number)
        event=parse({'success':True,'code':200,'data':{'status':'В пути','fio':'Не передавать','address':'Не передавать'}},number)
        self.assertEqual(event['label'],'В пути')
        self.assertEqual(event['date'],'')
        self.assertFalse(event['delivered'])
        self.assertNotIn('fio',event)
        self.assertNotIn('address',event)
        event=parse({'code':200,'data':{'status':{'code':'DELIVERED','name':'Вручено'}}},number)
        self.assertTrue(event['delivered'])
        event=parse({'code':200,'data':{'status':'Не вручено','statuses':[{'code':'DELIVERED','name':'Вручено','date':'2026-12-03'}]}},number)
        self.assertEqual(event['label'],'Не вручено')
        self.assertFalse(event['delivered'])

    @override_settings(CDEK_PUBLIC_TRACKING_ENABLED='1',CDEK_CLIENT_ID='',CDEK_CLIENT_SECRET='')
    def test_public_cdek_not_found_preserves_previous_status(self):
        previous={**EVENT,'delivered':False,'label':'В пути','source':'cdek_public'}
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='1234567890',shipment={'state':'manual','tracking':previous,'tracking_history':[previous],'checked_at':(timezone.now()-timedelta(hours=4)).isoformat()})
        not_found={'success':False,'code':404,'error':[{'message':'Заказ не найден','code':'cant_determine_order'}],'data':None}
        with patch('delivery.carriers.request',return_value=not_found):
            r=self.client.post(f'/api/profile/orders/{self.order.pk}/tracking/')
            self.assertEqual(r.status_code,409,r.content)
            self.assertIn('404',r.json()['detail'])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status,'shipped')
        self.assertEqual(self.order.shipment['tracking'],previous)
        self.assertEqual(self.order.shipment['tracking_history'],[previous])
        self.assertTrue(self.order.shipment['tracking_error'])
        self.assertEqual(BotMessage.objects.filter(order=self.order).count(),0)
        self.assertGreater(self.order.tracking_due,timezone.now()+timedelta(hours=3,minutes=59))

    @override_settings(POST_TRACKING_LOGIN='',POST_TRACKING_PASSWORD='',POST_TOKEN='',POST_USER_KEY='')
    def test_manual_post_fallback_has_no_refresh_or_worker_requests(self):
        Order.objects.filter(pk=self.order.pk).update(status='shipped',tracking_number='12345678901234',delivery_snapshot={'service':'russian_post'},shipment={'state':'manual'},tracking_due=timezone.now()-timedelta(hours=1))
        url=f'/api/profile/orders/{self.order.pk}/'
        self.assertFalse(self.client.get(url).json()['shipment']['can_refresh'])
        with patch('delivery.carriers.request') as transport:
            shipping.refresh_due()
            self.assertEqual(self.post_action('refresh').status_code,409)
            transport.assert_not_called()
