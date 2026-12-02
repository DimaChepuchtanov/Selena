import {useEffect,useState} from 'react';
import {adminApi} from '../api/admin';
import {priceLabel} from '../utils/format';
const titles={pending:'Ожидает оплаты',accepted:'Принят',assembling:'Собирается',shipped:'Передан в доставку',delivered:'Получен',cancelled:'Отменён'};
function AdminOrder({order,onUpdated}){
 const [status,setStatus]=useState(order.status),[tracking,setTracking]=useState(order.tracking_number),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function save(e){e.preventDefault();setBusy(true);setError('');try{const result=await adminApi.updateOrder(order.uuid,{status,...(tracking!==order.tracking_number?{tracking_number:tracking}:{})});onUpdated(result);}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <form className="profile-order-card" onSubmit={save}><header><div><h3>Заказ №{order.number}</h3><p>{order.customer} · {priceLabel(order.total)}</p></div><span>{titles[order.status]}</span></header><p className="profile-hint">{order.items.map(x=>x.name+' × '+x.quantity).join(' · ')}</p><div className="profile-fields"><label className="profile-field">Статус<select value={status} onChange={e=>setStatus(e.target.value)}>{[order.status,...order.next_statuses].map(s=><option key={s} value={s}>{titles[s]}</option>)}</select></label><label className="profile-field">Трек-номер<input maxLength={100} value={tracking} disabled={['delivered','cancelled'].includes(order.status)} onChange={e=>setTracking(e.target.value)}/></label></div>{error&&<p role="alert">{error}</p>}<button type="submit" className="button button--gold" disabled={busy||(status===order.status&&tracking===order.tracking_number)}>Сохранить статус</button></form>;
}
export function AdminOrdersPage(){
 const [orders,setOrders]=useState([]),[loading,setLoading]=useState(true),[error,setError]=useState('');
 function refresh(){setLoading(true);setError('');adminApi.orders().then(data=>setOrders(data.results)).catch(e=>setError(e.message)).finally(()=>setLoading(false));}
 useEffect(refresh,[]);
 return <section className="manage-panel"><div className="manage-panel-head"><h2>Заказы</h2><button type="button" className="button button--outline" onClick={refresh}>Обновить</button></div>{loading?<p role="status">Загружаем заказы...</p>:error?<p role="alert">{error}</p>:orders.length?orders.map(o=><AdminOrder key={o.uuid+o.status+o.tracking_number} order={o} onUpdated={updated=>setOrders(old=>old.map(x=>x.uuid===updated.uuid?updated:x))}/>):<p>Заказов пока нет.</p>}</section>;
}
