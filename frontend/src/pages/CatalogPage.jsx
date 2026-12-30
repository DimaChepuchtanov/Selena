import { startTransition, useMemo, useOptimistic } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useProducts } from '../hooks/useProducts';
import { ProductCard } from '../components/ProductCard';
import { SiteHeader } from '../components/SiteHeader';
import { SiteFooter } from '../components/SiteFooter';
import { CATEGORY_NAMES, itemCount, normalizeCategory } from '../utils/format';
import { filterAndSortProducts } from '../utils/catalogFilters';

const categories = Object.entries(CATEGORY_NAMES);
export function CatalogPage() {
  const [urlParams, setUrlParams] = useSearchParams();
  // Keep the controlled inputs in sync while React Router commits the new URL.
  const [params, showParams] = useOptimistic(urlParams);
  function setParams(next, options) {
    startTransition(() => {
      showParams(next);
      setUrlParams(next, options);
    });
  }
  const catalogSearch = params.toString();
  const selected=normalizeCategory(params.get('category'));
  const search=params.get('search')||'';
  const sort=['price-asc','price-desc','title'].includes(params.get('sort'))?params.get('sort'):'default';
  const inStock=params.get('stock')==='1';
  const {items,pending,error,retry}=useProducts(selected);
  function update(key,value,defaultValue=''){
    const next=new URLSearchParams(params);
    if(value===defaultValue||!value)next.delete(key);else next.set(key,value);
    setParams(next,{replace:key==='search'});
  }
  const displayed = useMemo(
    () => filterAndSortProducts(items, search, sort, inStock),
    [items, search, sort, inStock]
  );
  const select=key=>update('category',key,'all');
  return <div className="catalog-theme"><div className="sky" aria-hidden="true"/><SiteHeader catalogStyle/>
    <main>
      <section className="catalog-intro shell" aria-labelledby="catalog-title">
        <div className="breadcrumbs"><Link to="/">Главная</Link><span>/</span><span>Каталог</span></div>
        <div className="catalog-intro__inner"><div className="intro-copy"><span className="eyebrow"><span className="eyebrow__line"/> СОЗДАНО С ДУШОЙ</span><h1 id="catalog-title">Магия в каждой <em>детали</em></h1><p>Авторские колоды и особенные вещи, в которых встречаются символы, вдохновение и тихая красота.</p><div className="intro-note"><span className="mini-spark">✧</span> Каждая вещь — маленькая история</div></div>
          <div className="intro-orbit" aria-hidden="true"><div className="intro-orbit__ring intro-orbit__ring--outer"/><div className="intro-orbit__ring intro-orbit__ring--inner"/><span className="intro-orbit__star intro-orbit__star--one">✦</span><span className="intro-orbit__star intro-orbit__star--two">✧</span><div className="intro-orbit__moon"/><span className="intro-orbit__caption">THE MAGIC WITHIN</span></div></div>
      </section>
      <section className="catalog-section shell" aria-label="Товары каталога">
        <div className="catalog-toolbar"><div className="catalog-toolbar__left"><span className="overline">КОЛЛЕКЦИЯ</span><h2>Найдите своё <em>вдохновение</em></h2><p className="result-count" aria-live="polite">{pending ? 'Загрузка...' : itemCount(displayed.length)}</p></div>
        <div className="catalog-controls"><label className="search-field"><span aria-hidden="true">⌕</span><input value={search} onChange={e=>update('search',e.target.value)} type="search" placeholder="Поиск по каталогу" aria-label="Поиск товаров"/></label><label className="sort-field"><span className="visually-hidden">Сортировка</span><select value={sort} onChange={e => update('sort',e.target.value,'default')}><option value="default">По умолчанию</option><option value="price-asc">Сначала дешевле</option><option value="price-desc">Сначала дороже</option><option value="title">По названию</option></select><span aria-hidden="true">⌄</span></label></div></div>
        <div className="filter-row" role="group" aria-label="Категории товаров">{categories.map(([key,label]) => <button key={key} type="button" className={`filter-chip ${key === selected ? 'is-active' : ''}`} aria-pressed={key===selected} onClick={()=>select(key)}>{label}</button>)}</div>
        <label className="catalog-stock-filter"><input type="checkbox" checked={inStock} onChange={e=>update('stock',e.target.checked?'1':'')}/> Только в наличии</label>
        {error && <div className="api-status" role="alert">Не удалось загрузить товары: {error}. <button type="button" className="button button--outline" onClick={retry}>Повторить</button></div>}
        {pending ? <p className="sz-loading">Получаем товары из каталога...</p> : !error && displayed.length ? <div className="products-grid">{displayed.map(p => <ProductCard product={p} catalogSearch={catalogSearch} key={p.id}/>)}</div> : !error && <div className="empty-state"><span aria-hidden="true">☾</span><h3>Пока ничего не найдено</h3><p>Попробуйте выбрать другую категорию или изменить запрос.</p><button className="button button--outline" onClick={() => setParams(new URLSearchParams())}>Показать все товары</button></div>}
      </section>
      <section className="catalog-bottom shell"><div className="catalog-bottom__icon">✧</div><div><strong>Вещи, которым хочется доверить свою историю</strong><p>Откройте понравившуюся карточку, чтобы рассмотреть изображения и подробности.</p></div><Link to="/#collections" className="text-link">Все коллекции ↗</Link></section>
    </main><SiteFooter/>
  </div>;
}
