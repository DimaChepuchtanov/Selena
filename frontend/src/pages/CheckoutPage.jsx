import {useEffect,useRef,useState} from 'react';
import {Link,useNavigate,useParams} from 'react-router';
import {SiteHeader} from '../components/SiteHeader';
import {SiteFooter} from '../components/SiteFooter';
import {useAuth} from '../context/AuthContext';
import {useShop} from '../context/ShopContext';
import {getCheckout,getDelivery,submitOrder,getOrder,estimateDelivery} from '../api/profile';
import {CdekFinder} from './CdekFinder';
import {deliveryFields} from './ProfilePage';
import {priceLabel} from '../utils/format';

const services=[['cdek','СДЭК'],['russian_post','Почта России']];
function uuid(){
 if(crypto.randomUUID)return crypto.randomUUID();
 const bytes=crypto.getRandomValues(new Uint8Array(16));bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
 const s=Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('');
 return s.slice(0,8)+'-'+s.slice(8,12)+'-'+s.slice(12,16)+'-'+s.slice(16,20)+'-'+s.slice(20);
}
function Layout({title,children}){return <div className="profile-theme"><SiteHeader/><main className="shell profile-main"><header className="profile-intro"><div className="breadcrumbs"><Link to="/">Главная</Link><span>/</span><Link to="/cart">Корзина</Link></div><h1>{title}</h1></header>{children}</main><SiteFooter/></div>;}
export function CheckoutPage(){const {user}=useAuth();return <Checkout key={user.uuid} owner={user.uuid}/>;}
function Checkout({owner}){
 const shop=useShop(),navigate=useNavigate();
 const [quote,setQuote]=useState(null),[addresses,setAddresses]=useState(null),[service,setService]=useState('cdek'),[comment,setComment]=useState('');
 const [error,setError]=useState(''),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0),[attempt,setAttempt]=useState(null);
 const [stale,setStale]=useState(false),[loading,setLoading]=useState(true),[estimate,setEstimate]=useState(null),[calculating,setCalculating]=useState(false);
 const guard=useRef(false),alive=useRef(true);
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
 useEffect(()=>{
  if(shop.loading||shop.busy||shop.error||guard.current||attempt)return;
  let active=true;setLoading(true);setError('');
  Promise.all([getCheckout(owner),getDelivery(owner)]).then(([q,a])=>{if(active){setQuote(q);setAddresses(old=>old??a);setStale(false);}}).catch(e=>{if(active){setError(e.message);setQuote(null);}}).finally(()=>{if(active)setLoading(false);});
  return()=>{active=false;};
 },[owner,shop.loading,shop.busy,shop.error,revision]);
 const values=addresses?.[service]||{},mode=values.mode||'point';
 const fields=service==='cdek'?[...deliveryFields.cdek,mode==='point'?['delivery_point','Код ПВЗ СДЭК',true]:['address','Адрес доставки',true]]:deliveryFields.russian_post;
 function updateAddress(patch){setEstimate(null);setAddresses(old=>({...old,[service]:{...old?.[service],...patch}}));}
 function change(key,value){updateAddress({[key]:value,...(service==='cdek'&&['city','region'].includes(key)?{city_code:'',delivery_point:'',point_address:''}:key==='delivery_point'?{point_address:''}:{})});}
 function deliveryData(){const result=Object.fromEntries(fields.map(([key])=>[key,values[key]||'']));if(service==='cdek'){result.mode=mode;result.city_code=values.city_code||'';if(mode==='point')result.point_address=values.point_address||'';}return result;}
 async function calculate(){setCalculating(true);setEstimate(null);try{setEstimate(await estimateDelivery(owner,{service,delivery:deliveryData()}));}catch(e){setEstimate({available:false,detail:e.message});}finally{setCalculating(false);}}
 async function submit(e){
  e.preventDefault();if(guard.current||!quote?.enabled||!quote.messenger_ready||!quote.items.length||stale)return;
  guard.current=true;setBusy(true);setError('');
  const delivery=deliveryData();
  const payload=attempt||{token:uuid(),quote:quote.quote,service,delivery,comment};
  setAttempt(payload);
  try{const order=await submitOrder(owner,payload);if(alive.current){setAttempt(null);shop.orderChanged();navigate('/order-success/'+order.uuid,{replace:true});}}
  catch(e){if(alive.current){setError(e.message);if(e.status&&e.status<500){setAttempt(null);if(e.status===409)setStale(true);}}}
  finally{guard.current=false;if(alive.current)setBusy(false);}
 }
 function reload(){setEstimate(null);setAttempt(null);setQuote(null);setRevision(n=>n+1);shop.refresh();}
 return <Layout title="Оформление заказа">
 {shop.error&&<div role="alert" className="profile-warning">{shop.error} <button type="button" onClick={shop.refresh}>Повторить</button></div>}
 {(shop.loading||loading)&&!shop.error?<p role="status">Загружаем заказ...</p>:error&&!quote?<div role="alert" className="profile-warning">{error} <button type="button" onClick={reload}>Повторить</button></div>:quote&&<>
 {!quote.enabled&&<p className="profile-warning">Приём заявок пока отключён.</p>}
 {!quote.messenger_ready&&<div className="profile-warning">Для оформления заявки подтвердите хотя бы один мессенджер. <Link to="/profile?tab=messengers">Подключить мессенджер</Link><button type="button" onClick={reload}>Проверить подключение</button></div>}
 {quote.excluded.length>0&&<p className="profile-warning">Недоступные позиции не включены в заказ и останутся в корзине.</p>}
 {!quote.items.length?<div className="profile-content"><h2>Нет доступных выбранных товаров</h2><Link to="/cart">Вернуться в корзину</Link></div>:
 <form className="checkout-layout" onSubmit={submit}>
 <section className="profile-content"><h2>Получатель и доставка</h2><p className="profile-hint">Данные подставляются из профиля. Изменения относятся только к этому заказу.</p>
 <fieldset disabled={busy||calculating||!!attempt||!quote.enabled}>
 <div className="profile-service-tabs" role="group" aria-label="Служба доставки">{services.map(([key,name])=><button type="button" key={key} aria-pressed={service===key} className={service===key?'active':''} onClick={()=>{setEstimate(null);setService(key);}}>{name}</button>)}</div>
 {service==='cdek'&&<fieldset className="profile-modes"><legend>Способ получения</legend>{[['point','Пункт выдачи'],['courier','Курьер']].map(([key,name])=><label key={key}><input type="radio" name="mode" checked={mode===key} onChange={()=>change('mode',key)}/>{name}</label>)}</fieldset>}
 {service==='cdek'&&<CdekFinder key={service} owner={owner} values={{...values,mode}} onSelect={updateAddress} disabled={busy||calculating||!!attempt}/>}
 <div className="profile-fields">{fields.map(([key,title,required,type])=><label className="profile-field" key={key}><span>{title}{required?' *':''}</span><input name={key} type={type||'text'} required={required} maxLength={250} value={values[key]||''} onChange={e=>change(key,e.target.value)}/></label>)}</div>
 <label className="profile-field"><span>Комментарий к заказу</span><textarea maxLength={1000} value={comment} onChange={e=>setComment(e.target.value)}/></label>
 </fieldset></section>
 <aside className="cart-summary"><h2>Ваш заказ</h2>{quote.items.map(x=><div className="profile-list-row" key={x.id}><span>{x.name} × {x.quantity}</span><strong>{priceLabel(x.price*x.quantity)}</strong></div>)}
 <p className="sz-cart-total">Стоимость товаров: {priceLabel(quote.total)}</p><p className="profile-hint">Администратор согласует стоимость доставки и отправит реквизиты в подтверждённый мессенджер. Оплата вне сайта. Резерв на 24 часа.</p>
 <button type="button" className="button button--outline" disabled={busy||calculating||!!attempt} onClick={calculate}>{calculating?'Рассчитываем…':'Рассчитать доставку'}</button>
 {estimate&&(estimate.available?<p>Предварительно: {priceLabel(estimate.cost)}{estimate.days_min!=null?' · '+estimate.days_min+'–'+estimate.days_max+' дн.':''}{estimate.test?' (тестовый тариф)':''}. Итог согласует администратор.</p>:<p className="profile-hint">{estimate.detail} Заявку можно оформить вручную.</p>)}
 {error&&<p role="alert" className="profile-warning">{error}</p>}
 {stale&&<button type="button" className="button button--outline" onClick={reload}>Обновить расчёт</button>}
 {attempt&&!busy&&<p className="profile-hint">Ответ не получен. Повторите тот же запрос, чтобы не создать дубликат.</p>}
 <button className="button button--gold" type="submit" disabled={busy||calculating||stale||!quote.enabled||!quote.messenger_ready||shop.busy||!!shop.error}>{busy?'Оформляем…':attempt?'Повторить оформление':'Отправить заявку'}</button>
 <Link className="button button--outline" to="/cart">Вернуться в корзину</Link>{attempt&&!busy&&<Link to="/profile?tab=active">Проверить мои заказы</Link>}</aside></form>}
 </>}
 </Layout>;
}
export function OrderSuccessPage(){const {user}=useAuth(),{id}=useParams();return <Success key={user.uuid+':'+id} owner={user.uuid} id={id}/>;}
function Success({owner,id}){
 const [order,setOrder]=useState(null),[error,setError]=useState('');
 useEffect(()=>{let active=true;getOrder(owner,id).then(o=>{if(active)setOrder(o);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[owner,id]);
 return <Layout title="Ваш заказ"><section className="profile-content checkout-success">{error?<p role="alert">{error}</p>:!order?<p role="status">Загружаем заказ…</p>:<><h2>Заказ №{order.number}</h2><p>Заявка получена. Стоимость товаров: {priceLabel(order.total)}.</p><p>Администратор свяжется с вами через подтверждённый мессенджер. Не переводите деньги до согласования заказа. Резерв действует 24 часа.</p></>}<Link className="button button--gold" to="/profile?tab=active">Мои заказы</Link></section></Layout>;
}
