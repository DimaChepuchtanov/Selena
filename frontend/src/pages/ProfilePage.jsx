import {useEffect,useState} from 'react';
import {MessengerSettings} from './MessengerSettings';
import {CdekFinder} from './CdekFinder';
import {paymentLabel} from '../utils/orderLabels';
import {Link,useSearchParams} from 'react-router';
import {SiteHeader} from '../components/SiteHeader';
import {SiteFooter} from '../components/SiteFooter';
import {CartContents} from '../components/CartContents';
import {useAuth} from '../context/AuthContext';
import {useShop} from '../context/ShopContext';
import {isAdmin} from '../utils/authRoutes';
import {priceLabel} from '../utils/format';
import {getDelivery,saveDelivery,getOrders,getOrder,cancelOrder,checkTracking} from '../api/profile';

export const stages=[['pending','Новая заявка'],['negotiating','На согласовании'],['accepted','Подтверждён'],['assembling','Собирается'],['shipped','Передан в доставку'],['delivered','Получен']];
const label=status=>status==='cancelled'?'Отменён':stages.find(([key])=>key===status)?.[1]||'Неизвестный статус';
const date=value=>new Date(value).toLocaleDateString('ru-RU');
const tabs=[['active','Активные заказы'],['cart','Моя корзина'],['history','История заказов'],['delivery','Данные доставки'],['messengers','Мессенджеры'],['overview','Обзор']];
const common=[['fio','ФИО получателя',true],['phone','Телефон',true,'tel'],['region','Регион']];
export const deliveryFields={
 cdek:[...common,['email','Электронная почта',false,'email'],['country','Страна'],['city','Город',true],['postal_code','Почтовый индекс']],
 russian_post:[...common,['index','Почтовый индекс',true],['place','Населённый пункт',true],['street','Улица',true],['house','Дом',true],['corpus','Корпус'],['building','Строение'],['room','Квартира / офис']],
};
function useResource(load,keys){
 const [state,setState]=useState({loading:true,data:null,error:''}),[revision,retry]=useState(0);
 useEffect(()=>{let active=true;setState({loading:true,data:null,error:''});load().then(data=>{if(active)setState({loading:false,data,error:''});}).catch(e=>{if(active)setState({loading:false,data:null,error:e.message});});return()=>{active=false;};},[...keys,revision]);
 return {...state,retry:()=>retry(n=>n+1)};
}
function Resource({state,children}){
 if(state.loading)return <p role="status" className="sz-loading">Загружаем данные...</p>;
 if(state.error)return <div role="alert" className="profile-warning">{state.error} <button type="button" onClick={state.retry}>Повторить</button></div>;
 return children(state.data);
}
function Progress({status}){
 if(status==='cancelled')return <p className="profile-order-cancelled">Заказ отменён</p>;
 const at=stages.findIndex(([key])=>key===status);
 return <ol className="profile-progress" aria-label="Этапы выполнения заказа">{stages.map(([key,title],i)=><li key={key} className={i<at||status==='delivered'?'done':i===at?'current':''} aria-current={i===at?'step':undefined}><span>{i<at||status==='delivered'?'✓':i+1}</span><small>{title}</small></li>)}</ol>;
}
function OrderDetails({owner,id,onUpdated}){
 const state=useResource(()=>getOrder(owner,id),[owner,id]);
 return <Resource state={state}>{order=><div className="profile-order-details">
 <h3>Состав заказа</h3>{order.items.map((item,i)=><div className="profile-list-row" key={i}><span>{item.name} × {item.quantity}</span><strong>{priceLabel(item.price*item.quantity)}</strong></div>)}
 <h3>Доставка</h3>{Object.entries(order.delivery||{}).length?<dl>{Object.entries(order.delivery).map(([key,value])=><div key={key}><dt>{({service:'Служба доставки',fio:'Получатель',phone:'Телефон',address:'Адрес',city:'Город',delivery_point:'Пункт выдачи',index:'Индекс',place:'Населённый пункт',street:'Улица',house:'Дом',room:'Квартира'})[key]||key}</dt><dd>{typeof value==='object'?JSON.stringify(value):String(value)}</dd></div>)}</dl>:<p>Данные доставки не указаны.</p>}
 {order.comment&&<p>Комментарий: {order.comment}</p>}
 {order.payment_details&&<><h3>Реквизиты для оплаты</h3><p style={{whiteSpace:'pre-wrap'}}>{order.payment_details}</p><p>К оплате: {priceLabel(order.amount_due)}. Оплата вне сайта до окончания резерва.</p></>}
 {order.tracking_number&&<p>Трек-номер: <strong>{order.tracking_number}</strong> · <a target="_blank" rel="noreferrer" href={(order.shipment?.provider==='cdek'?'https://www.cdek.ru/ru/tracking/?order_id=':'https://www.pochta.ru/tracking?barcode=')+encodeURIComponent(order.tracking_number)}>Отследить у перевозчика</a></p>}
 {order.shipment?.tracking?.label&&<p>Доставка: {order.shipment.tracking.label} {order.shipment.tracking.location} {order.shipment.checked_at&&' · '+new Date(order.shipment.checked_at).toLocaleString('ru-RU')}</p>}
 {order.shipment?.history?.length>0&&<details><summary>История перемещения</summary>{[...order.shipment.history].reverse().map((h,i)=><div key={i} className="profile-list-row"><span>{h.label} {h.location}</span><time>{h.date}</time></div>)}</details>}
 <h3>История статусов</h3>{order.history.length?order.history.map((h,i)=><div className="profile-list-row" key={i}><span>{label(h.status)}</span><time>{new Date(h.changed_at).toLocaleString('ru-RU')}</time></div>):<p>Пока нет изменений статуса.</p>}
 </div>}</Resource>;
}
function OrderCard({order,owner,onCancelled}){
 const [open,setOpen]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function refreshTracking(){if(busy)return;setBusy(true);setError('');try{await checkTracking(owner,order.uuid);onCancelled();}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function cancel(){if(busy||!window.confirm('Отменить заказ №'+order.number+'?'))return;setBusy(true);setError('');try{await cancelOrder(owner,order.uuid);onCancelled();}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <article className="profile-order-card"><header><div><h3>Заказ №{order.number}</h3><p>{date(order.created_at)}</p></div><span className="profile-order-status">{label(order.status)}</span></header>
 <Progress status={order.status}/>
 <p>Оплата: {paymentLabel(order.payment_status)}{order.amount_due!==null&&order.amount_due!==undefined?' · '+priceLabel(order.amount_due):''}</p>
 {order.reserve_until&&['not_invoiced','awaiting'].includes(order.payment_status)&&<p>Резерв до {new Date(order.reserve_until).toLocaleString('ru-RU')}</p>}
 <p className="profile-hint">{order.items.map(i=>i.name+' × '+i.quantity).join(' · ')||'Состав заказа пока не указан'}</p>
 {order.tracking_number&&<div className="shipment-panel"><p>Трек-номер: {order.tracking_number}</p>{order.shipment?.tracking?.label&&<p>{order.shipment.tracking.label} · {order.shipment.tracking.location}</p>}{order.shipment?.checked_at&&<p className="profile-hint">Последняя проверка: {new Date(order.shipment.checked_at).toLocaleString('ru-RU')}</p>}{order.shipment?.tracking_error&&<p className="profile-hint">Не удалось получить новые данные. Показан последний известный статус.</p>}{order.shipment?.can_refresh?<button type="button" className="button button--outline" disabled={busy} onClick={refreshTracking}>{busy?'Проверяем…':'Проверить статус сейчас'}</button>:!['delivered','cancelled'].includes(order.status)&&<p className="profile-hint">Отслеживание на сайте перевозчика.</p>}<a href={(order.shipment?.provider==='cdek'?'https://www.cdek.ru/ru/tracking/?order_id=':'https://www.pochta.ru/tracking?barcode=')+encodeURIComponent(order.tracking_number)} target="_blank" rel="noreferrer">Отследить у перевозчика</a></div>}
 <footer><strong>{priceLabel(order.total)}</strong><button type="button" className="button button--outline" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'Скрыть подробности':'Подробнее о заказе №'+order.number}</button></footer>
 {order.can_cancel&&<button type="button" className="button button--outline" disabled={busy} onClick={cancel}>Отменить заказ</button>}{error&&<p role="alert" className="profile-warning">{error}</p>}
 {open&&<OrderDetails owner={owner} id={order.uuid}/>}</article>;
}
function Orders({owner,scope}){
 const state=useResource(()=>getOrders(owner,scope),[owner,scope]);
 return <><div className="profile-section-head"><div><h2>{scope==='active'?'Ваши активные заказы':'История заказов'}</h2><p className="profile-hint">{scope==='active'?'Следите за этапами выполнения и доставкой.':'Завершённые и отменённые заказы.'}</p></div><button type="button" className="button button--outline" onClick={state.retry}>Обновить</button></div>
 <Resource state={state}>{data=>data.results.length?data.results.map(order=><OrderCard key={order.uuid} order={order} owner={owner} onCancelled={state.retry}/>):<div className="profile-empty"><span>✧</span><h3>{scope==='active'?'Активных заказов пока нет':'История заказов пока пуста'}</h3><Link className="button button--outline" to="/catalog">Перейти в каталог</Link></div>}</Resource></>;
}
function DeliveryForm({owner,service,initial}){
 const [values,setValues]=useState(initial||{}),[saving,setSaving]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
 const mode=values.mode||'point';
 const list=service==='cdek'?[...deliveryFields.cdek,mode==='point'?['delivery_point','Код ПВЗ СДЭК',true]:['address','Адрес доставки',true]]:deliveryFields.russian_post;
 function change(key,value){setValues(v=>({...v,[key]:value,...(service==='cdek'&&['city','region'].includes(key)?{city_code:'',delivery_point:'',point_address:''}:key==='delivery_point'?{point_address:''}:{})}));setNotice('');}
 async function submit(e){e.preventDefault();setSaving(true);setError('');setNotice('');try{const data=Object.fromEntries(list.map(([k])=>[k,values[k]||'']));if(service==='cdek'){data.mode=mode;data.city_code=values.city_code||'';if(mode==='point')data.point_address=values.point_address||'';}const result=await saveDelivery(owner,service,data);setValues(result);setNotice('Данные доставки сохранены.');}catch(e){setError(e.message);}finally{setSaving(false);}}
 return <form className="profile-form" onSubmit={submit}>
 {service==='cdek'&&<fieldset className="profile-modes"><legend>Способ получения</legend>{[['point','Пункт выдачи'],['courier','Курьер']].map(([key,title])=><label key={key}><input type="radio" name="delivery-mode" checked={mode===key} onChange={()=>change('mode',key)}/>{title}</label>)}</fieldset>}
 {service==='cdek'&&<CdekFinder owner={owner} values={{...values,mode}} disabled={saving} onSelect={patch=>{setValues(v=>({...v,...patch}));setNotice('');}}/>}
 <div className="profile-fields">{list.map(([key,title,required,type])=><label className="profile-field" key={key}><span>{title}{required?' *':''}</span><input name={key} type={type||'text'} required={required} maxLength={250} value={values[key]||''} onChange={e=>change(key,e.target.value)}/></label>)}</div>
 {error&&<p role="alert" className="profile-warning">{error}</p>}{notice&&<p role="status" className="profile-success">{notice}</p>}
 <button className="button button--gold" type="submit" disabled={saving}>{saving?'Сохраняем...':'Сохранить данные доставки'}</button></form>;
}
function Delivery({owner}){
 const [service,setService]=useState('cdek');
 const state=useResource(()=>getDelivery(owner),[owner,service]);
 return <><h2>Данные доставки</h2><p className="profile-hint">Сохраните адреса для будущих заказов. Ранее оформленные заказы не изменятся.</p>
 <div className="profile-service-tabs" role="group" aria-label="Служба доставки">{[['cdek','СДЭК'],['russian_post','Почта России']].map(([key,title])=><button type="button" key={key} aria-pressed={service===key} className={service===key?'active':''} onClick={()=>setService(key)}>{title}</button>)}</div>
 <Resource state={state}>{data=><DeliveryForm key={service} owner={owner} service={service} initial={data[service]}/>}</Resource></>;
}
function Overview({owner,select}){
 const shop=useShop(),state=useResource(()=>Promise.all([getOrders(owner,'active'),getOrders(owner,'history')]),[owner]);
 return <><h2>Обзор аккаунта</h2><div className="profile-summary"><button type="button" onClick={()=>select('cart')}>Моя корзина<strong>{shop.cartCount}</strong></button><Resource state={state}>{([active,history])=><><button type="button" onClick={()=>select('active')}>Активные заказы<strong>{active.results.length}</strong></button><button type="button" onClick={()=>select('history')}>История заказов<strong>{history.results.length}</strong></button></>}</Resource></div><button type="button" className="button button--outline" onClick={()=>select('delivery')}>Редактировать данные доставки</button></>;
}
export function ProfilePage(){const {user}=useAuth();return <ProfileContent key={user.uuid}/>;}
function ProfileContent(){
 const {user,signOut}=useAuth(),shop=useShop(),[params,setParams]=useSearchParams();
 const selected=params.get('tab'),tab=tabs.some(([key])=>key===selected)?selected:'active';
 const [error,setError]=useState(''),[busy,setBusy]=useState(false);
 function select(key){setParams({tab:key});}
 async function logout(){setBusy(true);setError('');try{await signOut();}catch(e){setError(e.message);setBusy(false);}}
 return <div className="profile-theme"><SiteHeader/><main className="shell profile-main"><header className="profile-intro"><p className="home-section__kicker">ЛИЧНОЕ ПРОСТРАНСТВО</p><h1>Личный <em>кабинет</em></h1><p>Ваши заказы, корзина и данные доставки.</p></header>
 <div className="profile-layout profile-layout--orders"><section className="profile-content" key={tab}>
 {tab==='active'||tab==='history'?<Orders owner={user.uuid} scope={tab}/>:tab==='cart'?<><h2>Моя корзина</h2><CartContents/></>:tab==='delivery'?<Delivery owner={user.uuid}/>:tab==='messengers'?<MessengerSettings owner={user.uuid}/>:<Overview owner={user.uuid} select={select}/>}
 </section><aside className="profile-aside"><div className="profile-avatar" aria-hidden="true">✦</div><h2>{user.email}</h2><p className="profile-meta">Мой аккаунт</p><nav className="profile-nav" aria-label="Разделы профиля">{tabs.map(([key,title])=><button type="button" key={key} aria-pressed={tab===key} className={tab===key?'active':''} onClick={()=>select(key)}>{title}{key==='cart'&&shop.cartCount>0?' · '+shop.cartCount:''}</button>)}</nav>
 {isAdmin(user)&&<Link className="button button--outline" to="/manage">Панель управления</Link>}
 <button type="button" className="button button--outline profile-logout" disabled={busy} onClick={logout}>{busy?'Выходим...':'Выйти из аккаунта'}</button>{error&&<p role="alert">{error}</p>}</aside></div></main><SiteFooter/></div>;
}
