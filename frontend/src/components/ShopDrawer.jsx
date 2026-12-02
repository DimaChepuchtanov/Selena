import {Link} from 'react-router';
import {useShop} from '../context/ShopContext';
import {useAuth} from '../context/AuthContext';
import {CartContents} from './CartContents';
export function ShopDrawer(){
 const {cartOpen,setCartOpen}=useShop(),{status}=useAuth();if(!cartOpen)return null;const close=()=>setCartOpen(false);
 return <div className="sz-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)close();}}><aside className="sz-drawer" role="dialog" aria-modal="true" aria-label="Корзина"><div className="sz-drawer__head"><h2>Ваша корзина</h2><button type="button" onClick={close} aria-label="Закрыть">✕</button></div><CartContents onNavigate={close}/><p><Link to={status==='authenticated'?'/profile?tab=cart':'/auth?next=%2Fprofile%3Ftab%3Dcart'} onClick={close} className="sz-quiet">{status==='authenticated'?'Открыть корзину в профиле':'Войти, чтобы сохранить корзину'}</Link></p></aside></div>;
}
