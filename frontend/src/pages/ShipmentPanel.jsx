import {useState} from 'react';
import {adminApi} from '../api/admin';
import {priceLabel} from '../utils/format';
const labels={manual:'Ручное оформление',creating:'Запрос выполняется',unknown:'Требуется сверка',registered:'Оформлено у перевозчика'};
export function ShipmentPanel({order,onUpdated,onEstimate}){
 const shipment=order.shipment||{},provider=shipment.provider||order.delivery?.service;
 const [p,setP]=useState(shipment.package||{}),[estimate,setEstimate]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[external,setExternal]=useState(shipment.external_id||''),[number,setNumber]=useState(order.tracking_number||''),[sendingDate,setSendingDate]=useState('');
 const locked=['registered','creating','unknown'].includes(shipment.state),closed=['cancelled','delivered'].includes(order.status);
 async function action(kind,extra={}){
  setBusy(true);setError('');
  try{const r=await adminApi.shipment(order.uuid,{action:kind,...extra});if(kind==='estimate'){setEstimate(r);setP(r.package);if(['pending','negotiating'].includes(order.status)&&!r.test)onEstimate(String(r.cost));}else{onUpdated(r);setExternal(r.shipment?.external_id||'');setNumber(r.tracking_number||'');}}catch(e){setError(e.message);}finally{setBusy(false);}
 }
 function packageData(){const entries=['weight','length','width','height'].map(k=>[k,Number(p[k])]);return entries.every(([,v])=>!v)?null:Object.fromEntries(entries);}
 return <section className="shipment-panel"><h3>Доставка · {provider==='cdek'?'СДЭК':provider==='russian_post'?'Почта России':'не выбрана'}</h3><p>{labels[shipment.state]||labels.manual}{shipment.test?' (тестовое отправление)':''}</p>
 {shipment.external_id&&<p>Идентификатор: {shipment.external_id}</p>}
 {shipment.batch_name&&<p>Партия Почты России: {shipment.batch_name}</p>}
 {shipment.batch_state==='unknown'&&<p>Результат формирования партии неизвестен. Проверьте кабинет Почты России и привяжите ШПИ.</p>}
 {shipment.tracking?.label&&<p>Статус перевозчика: {shipment.tracking.label} · {shipment.tracking.location}</p>}
 {shipment.history?.length>0&&<details><summary>История перемещения</summary>{[...shipment.history].reverse().map((h,i)=><p key={i}>{h.date} · {h.label} {h.location}</p>)}</details>}
 {shipment.checked_at&&<p>Обновлено: {new Date(shipment.checked_at).toLocaleString('ru-RU')}</p>}
 {(shipment.error||error)&&<p role="alert" className="profile-warning">{error||shipment.error}</p>}
 {!closed&&!locked&&<><p className="profile-hint">Заполните фактические размеры посылки или оставьте все поля пустыми для расчёта по карточкам товаров.</p><div className="profile-fields">{[['weight','Вес, г',30000],['length','Длина, см',200],['width','Ширина, см',200],['height','Высота, см',200]].map(([k,label,max])=><label key={k} className="profile-field">{label}<input type="number" min="1" max={max} step="1" value={p[k]??''} onChange={e=>{setEstimate(null);setP(old=>({...old,[k]:e.target.value}));}}/></label>)}</div>
 <button type="button" className="button button--outline" disabled={busy} onClick={()=>action('estimate',{package:packageData()})}>Рассчитать доставку</button>
 {estimate&&<p>Предварительный тариф: {priceLabel(estimate.cost)}{estimate.test?' (тестовый)':''}. Стоимость согласуется отдельно.</p>}
 {shipment.can_create&&order.payment_status==='paid'&&['accepted','assembling'].includes(order.status)&&!order.tracking_number&&<button type="button" className="button button--gold" disabled={busy} onClick={()=>{if(window.confirm('Создать отправление у перевозчика? Возможны расходы.'))action('create',{package:packageData()});}}>Создать отправление</button>}</>}
 {!closed&&(order.tracking_number||shipment.external_id)&&<button type="button" className="button button--outline" disabled={busy} onClick={()=>action('refresh')}>Проверить статус сейчас</button>}
 {provider==='cdek'&&shipment.state==='registered'&&shipment.external_id&&<><button type="button" className="button button--outline" disabled={busy} onClick={()=>action('print')}>Запросить накладную</button>{shipment.print_id&&<a className="button button--outline" href={'/api/manage/orders/'+order.uuid+'/shipment/document/'} target="_blank" rel="noreferrer">Скачать накладную</a>}</>}
 {provider==='russian_post'&&shipment.external_id&&<>{shipment.can_create&&shipment.state==='registered'&&!shipment.batch_state&&!order.tracking_number&&order.payment_status==='paid'&&['accepted','assembling'].includes(order.status)&&<><label className="profile-field">Дата сдачи на Почту<input type="date" value={sendingDate} onChange={e=>setSendingDate(e.target.value)}/></label><button type="button" className="button button--gold" disabled={busy||!sendingDate} onClick={()=>{if(window.confirm('Сформировать партию из этого заказа?'))action('batch',{confirmed:true,sending_date:sendingDate});}}>Сформировать партию и получить ШПИ</button></>}<a className="button button--outline" href={'/api/manage/orders/'+order.uuid+'/shipment/document/'} target="_blank" rel="noreferrer">Скачать печатную форму Почты России</a><a className="button button--outline" href="https://otpravka.pochta.ru/" target="_blank" rel="noreferrer">Открыть кабинет Почты России для партии</a></>}
 {locked&&!closed&&(order.status!=='shipped'||shipment.state==='registered')&&<details><summary>Сверка с кабинетом перевозчика</summary><p>Сначала проверьте, было ли создано отправление. Снятие блокировки не отменяет отправление у перевозчика.</p><label className="profile-field">ID отправления<input value={external} onChange={e=>setExternal(e.target.value)}/></label><label className="profile-field">Трек-номер<input value={number} onChange={e=>setNumber(e.target.value)}/></label><button type="button" className="button button--outline" disabled={busy} onClick={()=>{if(window.confirm('Подтвердите сверку с перевозчиком.'))action('attach',{confirmed:true,external_id:external,tracking_number:number});}}>Привязать</button>{order.status!=='shipped'&&<button type="button" className="button button--outline" disabled={busy} onClick={()=>{if(window.confirm('Отправление точно не создано или отменено у перевозчика?'))action('release',{confirmed:true});}}>Снять блокировку</button>}</details>}
 </section>;
}
