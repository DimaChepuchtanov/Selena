import {Link} from 'react-router';
import {useShop} from '../context/ShopContext';
import {priceLabel,safeImageUrl} from '../utils/format';
export function CartContents({onNavigate}){
 const shop=useShop();
 return <>
 {shop.error&&<div role="alert" className="profile-warning">{shop.error} <button type="button" className="sz-quiet" onClick={shop.refresh}>Повторить</button></div>}
 {shop.notice&&<p role="status">{shop.notice}</p>}
 {shop.loading?<p role="status">Загружаем корзину...</p>:!shop.cart.length?<p>В корзине пока нет товаров.</p>:<>
 {shop.cart.map(item=><div className="sz-cart-item profile-cart-row" key={item.id}>
 <img src={safeImageUrl(item.image)} alt=""/><div className="profile-cart-description">
 {item.available===false&&item.stock===0?<strong>{item.name}</strong>:<Link to={'/product/'+item.id} onClick={onNavigate}><strong>{item.name}</strong></Link>}
 <div>{priceLabel(item.price)} / шт. {item.available===false?' · Недоступно в выбранном количестве':''}</div>
 <div className="profile-cart-controls"><button type="button" aria-label={'Уменьшить количество '+item.name} disabled={!shop.canEdit||item.quantity<=1} onClick={()=>shop.setQuantity(item.id,item.quantity-1)}>−</button><output aria-label={'Количество '+item.name}>{item.quantity}</output><button type="button" aria-label={'Увеличить количество '+item.name} disabled={!shop.canEdit||item.quantity>=Number(item.stock||0)} onClick={()=>shop.setQuantity(item.id,item.quantity+1)}>+</button><button type="button" className="sz-quiet" disabled={!shop.canEdit} onClick={()=>shop.removeFromCart(item.id)}>Удалить</button></div></div><span>{item.available===false?'—':priceLabel(item.price*item.quantity)}</span></div>)}
 <p className="sz-cart-total">Итого: {priceLabel(shop.total)}</p><p className="sz-muted">Оформление и оплата заказов будут доступны позднее. Недоступные позиции не входят в итог.</p></>}
 <Link className="button button--outline" to="/catalog" onClick={onNavigate}>Продолжить покупки</Link></>;
}
