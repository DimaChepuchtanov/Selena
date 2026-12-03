import {useEffect,useState} from 'react';
import {adminApi} from '../api/admin';

export function AdminMessengerPanel(){
 const [details,setDetails]=useState(''),[rows,setRows]=useState([]),[selected,setSelected]=useState(''),[messages,setMessages]=useState([]),[draft,setDraft]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{let active=true;Promise.all([adminApi.paymentSettings(),adminApi.conversations()]).then(([p,c])=>{if(active){setDetails(p.details);setRows(c.results);}}).catch(e=>active&&setError(e.message));return()=>{active=false;};},[]);
 useEffect(()=>{let active=true;setMessages([]);setDraft('');if(!selected)return;
 const refresh=()=>adminApi.conversation(selected).then(r=>{if(active)setMessages(r.results);}).catch(e=>{if(active)setError(e.message);});
 refresh();const timer=setInterval(refresh,5000);return()=>{active=false;clearInterval(timer);};},[selected]);
 async function save(e){e.preventDefault();setBusy(true);setError('');try{const result=await adminApi.savePaymentSettings(details);setDetails(result.details);setNotice('Реквизиты сохранены.');}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function send(e){e.preventDefault();setBusy(true);setError('');try{const result=await adminApi.sendMessage(selected,draft);setMessages(result.results);setDraft('');}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <div className="profile-order-card"><h2>Реквизиты продавца</h2>
 <form className="profile-form" onSubmit={save}><label className="profile-field">Реквизиты для перевода<textarea required maxLength={1800} value={details} onChange={e=>{setDetails(e.target.value);setNotice('');}}/></label><p>Передаются покупателю после подтверждения заявки. Изменения не затрагивают уже выставленные реквизиты.</p><button className="button button--gold" disabled={busy}>Сохранить реквизиты</button></form>
 {notice&&<p role="status">{notice}</p>}{error&&<p role="alert">{error}</p>}
 <h2>Переписка с покупателями</h2><button className="button button--outline" type="button" disabled={busy} onClick={()=>adminApi.conversations().then(r=>setRows(r.results)).catch(e=>setError(e.message))}>Обновить список</button>
 <label className="profile-field">Собеседник<select disabled={busy} value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Выберите покупателя</option>{rows.map(r=><option key={r.id} value={r.id}>{r.customer} · {r.provider} · {r.external_id}</option>)}</select></label>
 {selected&&<><div className="admin-chat" aria-label="Переписка">{messages.map(m=><article key={m.id} className={'admin-chat-message '+(m.direction==='in'?'incoming':'outgoing')}><small>{m.direction==='in'?'Покупатель':'Магазин'} · {new Date(m.created_at).toLocaleString('ru-RU')} · {({queued:'В очереди',sent:'Отправлено',failed:'Ошибка доставки',received:'Получено',skipped:'Не отправлено'})[m.state]||m.state}</small><p>{m.text}</p></article>)}</div>
 <form onSubmit={send}><label className="profile-field">Сообщение покупателю<textarea maxLength={3900} required value={draft} onChange={e=>setDraft(e.target.value)}/></label><button className="button button--gold" disabled={busy||!draft.trim()}>Отправить</button></form></>}</div>;
}
