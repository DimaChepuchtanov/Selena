import {useEffect,useState} from 'react';
import {getMessengers,messengerAction,unlinkMessenger} from '../api/profile';

const names={telegram:'Telegram',vk:'ВКонтакте'};
export function MessengerSettings({owner}){
 const [rows,setRows]=useState([]),[error,setError]=useState(''),[busy,setBusy]=useState(false),[pending,setPending]=useState(null),[code,setCode]=useState('');
 async function refresh(){try{setRows((await getMessengers(owner)).results);setError('');}catch(e){setError(e.message);}}
 useEffect(()=>{refresh();},[owner]);
 async function start(provider){setBusy(true);setError('');setCode('');try{setPending({provider,...await messengerAction(owner,provider,{action:'start'})});}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function verify(e){e.preventDefault();setBusy(true);setError('');try{await messengerAction(owner,pending.provider,{action:'verify',token:pending.token,code});setPending(null);setCode('');await refresh();}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function unlink(provider){if(!window.confirm('Отвязать мессенджер?'))return;setBusy(true);try{await unlinkMessenger(owner,provider);await refresh();}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <><h2>Мессенджеры</h2><p className="profile-hint">Подтвердите хотя бы один канал для уведомлений о заказах и связи с продавцом.</p>
 {error&&<p role="alert" className="profile-warning">{error}</p>}
 {rows.map(row=><article className="profile-order-card" key={row.provider}><h3>{names[row.provider]}</h3>
 {row.external_id?<><p>Подтверждённый ID: {row.external_id}</p><button className="button button--outline" type="button" disabled={busy} onClick={()=>unlink(row.provider)}>Отвязать</button></>:<><p>{row.configured?'Не подключён':'Бот пока не настроен'}</p><button className="button button--gold" type="button" disabled={busy||!row.configured} onClick={()=>start(row.provider)}>Подключить {names[row.provider]}</button></>}
 </article>)}
 {pending&&<form className="profile-form" onSubmit={verify}><h3>Подключение {names[pending.provider]}</h3>
 <p>Откройте бота в новой вкладке. Для ВКонтакте разрешите сообщения сообщества. Отправьте команду ниже (Telegram также поддерживает запуск по ссылке).</p>
 <a className="button button--outline" href={pending.url} target="_blank" rel="noreferrer">Открыть бота</a>
 <p>Одноразовая команда (10 минут):</p><input aria-label="Команда привязки" readOnly value={'/link '+pending.token} onFocus={e=>e.target.select()}/>
 <label className="profile-field">Код из сообщения бота<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={e=>setCode(e.target.value)}/></label>
 <button className="button button--gold" disabled={busy} type="submit">Подтвердить</button></form>}
 <button type="button" className="button button--outline" disabled={busy} onClick={refresh}>Обновить</button></>;
}
