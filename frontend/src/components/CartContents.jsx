import {useEffect,useRef,useState} from 'react';
import {Link} from 'react-router';
import {useShop} from '../context/ShopContext';
import {priceLabel,safeImageUrl} from '../utils/format';
const reason=item=>item.reason==='unavailable'?'Товар снят с продажи':item.stock===0?'Нет в наличии':'Доступно только '+item.stock+' шт.';
export function CartContents({onNavigate,full=false}){
 const shop=useShop(),[confirm,setConfirm]=useState(false);
 const selectAll=useRef(null),eligible=shop.cart.filter(i=>i.available!==false);
 const chosen=eligible.filter(i=>i.selected!==false);
 useEffect(()=>{if(selectAll.current)selectAll.current.indeterminate=chosen.length>0&&chosen.length<eligible.length;},[chosen.length,eligible.length]);
 const rows=<div className="cart-lines">
 {shop.error&&<div role="alert" className="profile-warning">{shop.error} <button type="button" className="sz-quiet" onClick={shop.refresh}>Повторить</button></div>}
 {shop.notice&&<p role="status">{shop.notice}</p>}
 {shop.busy&&<p role="status" className="sz-muted">Сохраняем изменения корзины…</p>}
 {shop.loading?<p role="status">Загружаем корзину...</p>:!shop.cart.length?<p>В корзине пока нет товаров.</p>:<>
 <div className="cart-toolbar"><label><input ref={selectAll} type="checkbox" checked={eligible.length>0&&chosen.length===eligible.length} disabled={!shop.canEdit||!eligible.length} onChange={e=>shop.selectItems(eligible.map(i=>i.id),e.target.checked)}/> Выбрать всё</label><button type="button" className="sz-quiet" disabled={!shop.canEdit} onClick={()=>setConfirm(true)}>Очистить корзину</button></div>
 {confirm&&<div className="profile-warning" role="group" aria-label="Подтверждение очистки"><p>Удалить все товары из корзины?</p><button type="button" disabled={!shop.canEdit} onClick={()=>{setConfirm(false);shop.clearCart();}}>Удалить все товары</button> <button type="button" onClick={()=>setConfirm(false)}>Отмена</button></div>}
 {shop.cart.map(item=><div className="sz-cart-item profile-cart-row" key={item.id}>
 <input className="cart-check" type="checkbox" aria-label={'Выбрать '+item.name} checked={item.available!==false&&item.selected!==false} disabled={!shop.canEdit||item.available===false} onChange={e=>shop.selectItems([item.id],e.target.checked)}/>
 <img src={safeImageUrl(item.image)} alt=""/><div className="profile-cart-description">
 {item.reason==='unavailable'?<strong>{item.name}</strong>:<Link to={'/product/'+item.id} onClick={onNavigate}><strong>{item.name}</strong></Link>}
 <div>{priceLabel(item.price)} / шт.</div><div className={item.available===false?'cart-unavailable':'cart-available'}>{item.available===false?reason(item):'В наличии: '+item.stock+' шт.'}</div>
 <div className="profile-cart-controls"><button type="button" aria-label={'Уменьшить количество '+item.name} disabled={!shop.canEdit||item.quantity<=1||item.reason==='unavailable'} onClick={()=>shop.changeQuantity(item.id,-1)}>−</button><output aria-label={'Количество '+item.name}>{item.quantity}</output><button type="button" aria-label={'Увеличить количество '+item.name} disabled={!shop.canEdit||item.quantity>=Math.min(Number(item.stock||0),10000)} onClick={()=>shop.changeQuantity(item.id,1)}>+</button><button type="button" className="sz-quiet" disabled={!shop.canEdit} onClick={()=>shop.removeFromCart(item.id)}>Удалить</button></div></div><span>{item.available===false?'—':priceLabel(item.price*item.quantity)}</span></div>)}
 </>}
 <Link className="button button--outline" to="/catalog" onClick={onNavigate}>Продолжить покупки</Link>
 </div>;
 const summary=<aside className="cart-summary" aria-label="Итог корзины"><h3>Ваш заказ</h3><p>Выбрано товаров: <output>{shop.selectedCount}</output></p><p className="sz-cart-total">Итого: <output>{priceLabel(shop.selectedTotal)}</output></p><p className="sz-muted">Недоступные и невыбранные позиции не входят в итог. Доставка рассчитывается при оформлении.</p>{full?<>{shop.canEdit&&shop.selectedCount>0?<Link className="button button--gold" to="/checkout" onClick={onNavigate}>Оформить заказ</Link>:<button type="button" className="button button--gold" disabled>Оформить заказ</button>}</>:<Link className="button button--gold" to="/cart" onClick={onNavigate}>Перейти в корзину</Link>}</aside>;
 return <div className={full?'cart-layout':'cart-compact'} aria-busy={shop.busy}>{rows}{!shop.loading&&shop.cart.length>0&&summary}</div>;
}
