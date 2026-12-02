import {Link} from 'react-router';
import {SiteHeader} from '../components/SiteHeader';
import {SiteFooter} from '../components/SiteFooter';
import {CartContents} from '../components/CartContents';
import {useAuth} from '../context/AuthContext';

export function CartPage(){
 const {status}=useAuth();
 return <div className="profile-theme"><SiteHeader/><main className="shell profile-main">
 <header className="profile-intro"><div className="breadcrumbs"><Link to="/">Главная</Link><span>/</span><span>Корзина</span></div><p className="home-section__kicker">ВАШИ ВЫБРАННЫЕ ТОВАРЫ</p><h1>Ваша <em>корзина</em></h1><p>Проверьте количество и выберите товары для покупки.</p></header>
 {status==='guest'&&<p className="profile-warning">Корзина сохранена в этом браузере. <Link to="/auth?next=%2Fcart">Войдите</Link>, чтобы получить доступ с других устройств.</p>}
 <CartContents full/>
 </main><SiteFooter/></div>;
}
