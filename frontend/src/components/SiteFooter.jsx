import { Link } from 'react-router';
import { VkLink } from './VkLink';

export function SiteFooter() {
  return <footer className="site-footer">
    <div className="shell footer-inner">
      <span className="footer-brand">SELENA ZNAJU <span>✦</span></span>
      <span>Авторские карты Таро · Создано с любовью</span>
      <div className="footer-links">
        <VkLink className="footer-vk" showText/>
        <Link to="/catalog">Вернуться к каталогу ↑</Link>
      </div>
    </div>
  </footer>;
}
