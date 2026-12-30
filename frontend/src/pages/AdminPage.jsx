import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, Outlet, useLocation, useNavigate, useParams } from 'react-router';
import { adminApi } from '../api/admin';
import { ProductShowcase } from '../components/ProductShowcase';
import { SiteHeader } from '../components/SiteHeader';
import { SiteFooter } from '../components/SiteFooter';
import { DEFAULT_IMAGE, normalizeCharacteristics, priceLabel } from '../utils/format';
import { planProductSave, productForm } from '../utils/productEditor';

function Msg({message,kind='info'}) { return message ? <div role={kind==='error'?'alert':'status'} className={`manage-message manage-message--${kind}`}>{message}</div> : null; }

export function AdminLayout() {
  const [access,setAccess] = useState({loading:true,ok:false,error:''});
  useEffect(()=>{let mounted=true;adminApi.me().then(u=>mounted&&setAccess({loading:false,ok:true,user:u,error:''})).catch(e=>mounted&&setAccess({loading:false,ok:false,error:e.message,status:e.status}));return ()=>{mounted=false;};},[]);
  return <div className="catalog-theme manage-theme"><div className="sky" aria-hidden="true"/><SiteHeader/>
    <main className="manage-page shell">
      <div className="manage-top"><div><span className="overline">SELENA ZNAJU · УПРАВЛЕНИЕ</span><h1>Панель <em>управления</em></h1><p>Каталоги, товары, фотографии и проверка публикации.</p></div><Link to="/catalog" className="button button--outline">На сайт ↗</Link></div>
      {access.loading ? <p className="sz-loading">Проверяем права доступа...</p> : !access.ok ? <div className="manage-gate"><h2>Доступ ограничен</h2><p>{access.status===403 ? 'Для управления каталогом требуется вход с ролью «Администратор».' : access.error}</p><Link className="button button--gold" to="/auth?next=%2Fmanage">Войти как администратор</Link></div> : <><div className="manage-bar"><nav className="manage-nav" aria-label="Разделы управления"><Link to="/manage">Товары</Link><Link to="/manage/catalogs">Каталоги</Link><Link to="/manage/orders">Заказы</Link><Link to="/manage/products/new">+ Добавить товар</Link></nav><span className="manage-account">{access.user.login}</span></div><Outlet/></>}
    </main><SiteFooter/>
  </div>;
}

export function AdminCatalogsPage() {
  const [items,setItems]=useState([]),[loading,setLoading]=useState(true),[error,setError]=useState('');
  useEffect(()=>{let active=true;adminApi.catalogs().then(rows=>active&&setItems(rows)).catch(e=>active&&setError(e.message)).finally(()=>active&&setLoading(false));return()=>{active=false;};},[]);
  return <section className="manage-panel"><div className="manage-panel-head"><h2>Каталоги</h2><span>2 постоянных раздела</span></div>
    <p>Каталоги фиксированы. Добавление, перенос и редактирование товаров доступны в разделе «Товары».</p>
    <Msg message={error} kind="error"/>{loading?<p className="sz-loading">Загружаем каталоги...</p>:<div className="manage-table-wrap"><table className="manage-table"><thead><tr><th>Название</th><th>Код</th><th>Товаров</th></tr></thead><tbody>{items.map(item=><tr key={item.id}><td><strong>{item.name}</strong></td><td>{item.code}</td><td>{item.product_count??0}</td></tr>)}</tbody></table></div>}
    <Link className="button button--outline" to="/manage">Управление товарами</Link>
  </section>;
}

export function AdminProductsPage() {
  const [items,setItems] = useState([]),[query,setQuery]=useState(''),[loading,setLoading]=useState(true),[error,setError]=useState('');
  async function refresh(){setItems(await adminApi.products());}
  useEffect(()=>{refresh().catch(e=>setError(e.message)).finally(()=>setLoading(false));},[]);
  const shown=useMemo(()=>items.filter(p=>`${p.name} ${p.catalog_name}`.toLocaleLowerCase('ru').includes(query.toLocaleLowerCase('ru'))),[items,query]);
  async function remove(item){if(!window.confirm(`Удалить товар «${item.name}» со всеми фотографиями? Это нельзя отменить.`))return;setError('');try{await adminApi.deleteProduct(item.uuid);await refresh();}catch(e){setError(e.message);}}
  return <section className="manage-panel"><div className="manage-panel-head"><div><h2>Товары</h2><p>Черновики видны только администраторам.</p></div><Link className="button button--gold" to="/manage/products/new">+ Новый товар</Link></div><Msg message={error} kind="error"/><input className="manage-search" type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Поиск по названию или каталогу"/>
    {loading?<p className="sz-loading">Получаем товары...</p>:<div className="manage-table-wrap"><table className="manage-table"><thead><tr><th>Обложка</th><th>Товар</th><th>Цена</th><th>Остаток</th><th>Статус</th><th>Действия</th></tr></thead><tbody>{shown.map(p=><tr key={p.uuid}><td><img className="manage-cover" src={p.images?.find(i=>i.is_primary)?.url||p.images?.[0]?.url||DEFAULT_IMAGE} alt=""/></td><td><strong>{p.name}</strong><small>{p.catalog_name}</small></td><td>{priceLabel(p.price)}</td><td>{p.stock}</td><td><span className={p.is_published?'manage-state manage-state--on':'manage-state'}>{p.is_published?'Опубликован':'Черновик'}</span></td><td><Link className="manage-link" to={`/manage/products/${p.uuid}/edit`}>Редактировать</Link>{p.is_published&&<Link className="manage-link" to={`/product/${p.uuid}`}>Смотреть</Link>}<button className="manage-link manage-link--danger" onClick={()=>remove(p)}>Удалить</button></td></tr>)}</tbody></table></div>}
    {!loading&&shown.length===0&&<p className="sz-muted">Товары не найдены.</p>}
  </section>;
}

const emptyForm={name:'',describe:'',characteristics:[],price:'',stock:'0',catalog:'',is_published:false,weight_g:'0',length_cm:'0',width_cm:'0',height_cm:'0'};
function previewItem(form,photos,catalogs,primaryKey,id) {
  const sorted=[...photos].sort((a,b)=>Number(b.key===primaryKey)-Number(a.key===primaryKey));
  const name= form.name.trim() || 'Название новой колоды';
  return {
    id:id||'preview',name,price:Number(form.price)||0,stock:Number(form.stock)||0,
    catalog_name:catalogs.find(c=>String(c.id)===String(form.catalog))?.name||'Карточки',
    category:catalogs.find(c=>String(c.id)===String(form.catalog))?.code||'cards',
    description:form.describe,full_description:form.describe,
    characteristics:normalizeCharacteristics(form.characteristics),
    images:sorted.length?sorted.map(p=>p.url):[DEFAULT_IMAGE]
  };
}

export function AdminProductEditor() {
  const {id}=useParams();
  const navigate=useNavigate();
  const { state: navigation } = useLocation();
  const editing=Boolean(id);
  const [original, setOriginal] = useState(null);
  const nextRow = useRef(0);
  const [catalogs,setCatalogs]=useState([]),[form,setForm]=useState(emptyForm),[photos,setPhotos]=useState([]),[primaryKey,setPrimaryKey]=useState(null),[removed,setRemoved]=useState([]);
  const [loading,setLoading]=useState(true),[saving,setSaving]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[previewOpen,setPreviewOpen]=useState(false);
  const createdUrls = useRef(new Set());
  useEffect(() => {
    for (const url of createdUrls.current) {
      if (!photos.some(photo => photo.url === url)) {
        URL.revokeObjectURL(url);
        createdUrls.current.delete(url);
      }
    }
  }, [photos]);
  useEffect(() => () => {for(const url of createdUrls.current) URL.revokeObjectURL(url);}, []);

  function loadEditor(product, categories) {
    setOriginal(product);
    setForm(product ? productForm(product) : { ...emptyForm, catalog: String(categories[0]?.id || '') });
    const list = product?.images.map(img => ({ key: `saved:${img.id}`, id: img.id, url: img.url })) || [];
    const primary = product?.images.find(img => img.is_primary);
    setPhotos(list);
    setPrimaryKey(primary ? `saved:${primary.id}` : list[0]?.key || null);
    setRemoved([]);
  }
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(navigation?.saveError || '');
    setNotice(navigation?.saveNotice || '');
    setCatalogs([]);
    Promise.all([adminApi.catalogs(), editing ? adminApi.product(id) : null])
      .then(([categories, product]) => {
        if (!active) return;
        setCatalogs(categories);
        loadEditor(product, categories);
      })
      .catch(e => active && setError(e.message))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [id, editing]);
  function change(name,value){setForm(s=>({...s,[name]:value}));}
  function addCharacteristic(){
    const key = `new:${nextRow.current++}`;
    setForm(s=>s.characteristics.length>=30?s:{...s,characteristics:[...s.characteristics,{key,name:'',value:''}]});
  }
  function changeCharacteristic(key,field,value){
    setForm(s=>({...s,characteristics:s.characteristics.map(item=>item.key===key?{...item,[field]:value}:item)}));
  }
  function removeCharacteristic(key){
    setForm(s=>({...s,characteristics:s.characteristics.filter(item=>item.key!==key)}));
  }
  function addFiles(e){
    const files=[...e.target.files];e.target.value='';
    const valid=files.filter(f=>['image/jpeg','image/png','image/webp'].includes(f.type)&&f.size<=10*1024*1024);
    if(valid.length!==files.length)setError('Допустимы JPG, PNG и WebP размером до 10 МБ каждый.');
    const newPhotos=valid.map(file=>{const url=URL.createObjectURL(file);createdUrls.current.add(url);return {key:url,file,url};});
    setPhotos(existing=>[...existing,...newPhotos]);
    if(!primaryKey && newPhotos.length)setPrimaryKey(newPhotos[0].key);
  }
  function removePhoto(photo){setPhotos(current=>current.filter(x=>x.key!==photo.key));if(photo.id)setRemoved(r=>[...r,photo.id]);if(primaryKey===photo.key)setPrimaryKey(photos.find(x=>x.key!==photo.key)?.key||null);}
  const preview=previewItem(form,photos,catalogs,primaryKey,id);

  async function save(e) {
    e.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    let savedId = id;
    try {
      const { fields, publish } = planProductSave(form, original);
      if (!editing) {
        savedId = (await adminApi.createProduct(fields)).uuid;
      } else if (Object.keys(fields).length) {
        const updated = await adminApi.updateProduct(savedId, fields);
        setOriginal(updated);
        setForm({ ...productForm(updated), is_published: publish || updated.is_published });
      }

      // Upload replacements before deleting photos. Remember each successful write for retries.
      const ids = new Map(photos.filter(p => p.id).map(p => [p.key, p.id]));
      for (const photo of photos.filter(p => p.file)) {
        const uploaded = await adminApi.upload(savedId, photo.file);
        ids.set(photo.key, uploaded.id);
        setPhotos(current => current.map(p => p.key === photo.key
          ? { key: p.key, id: uploaded.id, url: uploaded.url } : p));
      }
      const cover = ids.get(primaryKey);
      if (cover && cover !== original?.images.find(img => img.is_primary)?.id) {
        await adminApi.setCover(savedId, cover);
      }
      for (const photoId of removed) {
        await adminApi.deletePhoto(savedId, photoId);
        setRemoved(current => current.filter(value => value !== photoId));
      }
      const updated = publish
        ? await adminApi.updateProduct(savedId, { is_published: true })
        : await adminApi.product(savedId);
      const saveNotice = 'Товар сохранён. ' + (updated.is_published ? 'Он опубликован.' : 'Он остаётся в черновиках.');
      if (editing) {
        loadEditor(updated, catalogs);
        setNotice(saveNotice);
      } else {
        navigate(`/manage/products/${savedId}/edit`, { replace: true, state: { saveNotice } });
      }
    } catch (e) {
      const saveError = `Не удалось завершить сохранение: ${e.message}`;
      if (!editing && savedId) {
        navigate(`/manage/products/${savedId}/edit`, {
          replace: true, state: { saveError: `${saveError} Проверьте сохранённый товар и фотографии.` },
        });
      } else {
        setError(saveError);
      }
    } finally {
      setSaving(false);
    }
  }

  if(loading)return <p className="sz-loading">Загружаем редактор...</p>;
  if (!catalogs.length && error) return <Msg message={error} kind="error"/>;
  return <section className="manage-panel manage-editor"><div className="manage-panel-head"><div><Link className="manage-back" to="/manage">← Все товары</Link><h2>{editing?'Редактирование товара':'Добавление товара'}</h2><p>Заполните данные, отметьте главное фото и проверьте внешний вид карточки.</p></div><button type="button" className="button button--outline" onClick={()=>setPreviewOpen(true)}>✧ Предпросмотр на сайте</button></div>
    <Msg message={error} kind="error"/><Msg message={notice} kind="success"/>
    <form onSubmit={save} className="manage-form"><fieldset disabled={saving}><div className="manage-fields">
      <label className="manage-field">Название товара<input required maxLength={200} value={form.name} onChange={e=>change('name',e.target.value)} placeholder="Например: Оракул Мятный ангел"/></label>
      <label className="manage-field">Каталог<select required value={form.catalog} onChange={e=>change('catalog',e.target.value)}><option value="">Выберите каталог</option>{catalogs.map(c=><option value={c.id} key={c.id}>{c.name}</option>)}</select></label>
      {!catalogs.length&&<div className="manage-message manage-message--error">Каталоги отсутствуют. Проверьте применение миграций Django.</div>}
      <label className="manage-field">Цена, ₽<input type="number" min="0" step="1" required value={form.price} onChange={e=>change('price',e.target.value)} placeholder="3455"/></label>
      <label className="manage-field">Остаток, шт.<input type="number" min="0" step="1" required value={form.stock} onChange={e=>change('stock',e.target.value)}/></label>
      <h3 className="manage-field--full">Параметры упаковки одной единицы (0 — неизвестно)</h3>
      {[['weight_g','Вес, г',30000],['length_cm','Длина, см',200],['width_cm','Ширина, см',200],['height_cm','Высота, см',200]].map(([key,label,max])=><label className="manage-field" key={key}>{label}<input type="number" min="0" max={max} step="1" required value={form[key]} onChange={e=>change(key,e.target.value)}/></label>)}
      <section className="manage-characteristics manage-field--full" aria-label="Характеристики товара">
        <h3>Характеристики товара</h3>
        <p className="sz-muted">Отображаются под названием товара. Добавьте до 30 индивидуальных параметров.</p>
        {form.characteristics.map((item,index)=><div className="manage-characteristic-row" key={item.key}>
          <label className="manage-field">Название характеристики<input required maxLength={100} value={item.name} onChange={e=>changeCharacteristic(item.key,'name',e.target.value)} placeholder="Например: Количество карт"/></label>
          <label className="manage-field">Значение<input required maxLength={300} value={item.value} onChange={e=>changeCharacteristic(item.key,'value',e.target.value)} placeholder="Например: 69"/></label>
          <button type="button" className="button button--outline manage-characteristic-remove" aria-label={`Удалить характеристику ${index+1}`} onClick={()=>removeCharacteristic(item.key)}>×</button>
        </div>)}
        <button type="button" className="button button--outline" disabled={form.characteristics.length>=30} onClick={addCharacteristic}>+ Добавить характеристику</button>
      </section>
      <label className="manage-field manage-field--full">Описание и история создания<textarea rows={7} value={form.describe} onChange={e=>change('describe',e.target.value)} placeholder="Художественная концепция, символика и история создания товара..."/></label>
      <label className="manage-publish"><input type="checkbox" checked={form.is_published} onChange={e=>change('is_published',e.target.checked)}/><span><strong>Опубликовать после сохранения</strong><small>Если выключено, карточка видна только администраторам.</small></span></label>
    </div>
    <div className="manage-photo-panel"><div className="manage-photo-head"><div><h3>Фотографии товара</h3><p>Загрузите несколько изображений. Отметьте главную обложку — она будет первой в каталоге и галерее.</p></div><label className="manage-upload">+ Добавить фото<input type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={addFiles}/></label></div>
      <div className="manage-photo-grid">{photos.map((photo,index)=><article key={photo.key} className={`manage-photo ${photo.key===primaryKey?'manage-photo--primary':''}`}><img src={photo.url} alt={`Фотография ${index+1}`}/><label className="manage-radio"><input type="radio" name="primaryPhoto" checked={photo.key===primaryKey} onChange={()=>setPrimaryKey(photo.key)}/> Главная обложка</label>{photo.file&&<span className="manage-photo-new">Новая</span>}<button type="button" className="manage-photo-remove" onClick={()=>removePhoto(photo)} aria-label="Удалить фотографию">×</button></article>)}
        {!photos.length&&<div className="manage-no-photo"><img src={DEFAULT_IMAGE} alt="Обложка по умолчанию"/><p>Фотографии не добавлены. На сайте появится стандартная обложка.</p></div>}
      </div><p className="sz-muted">JPG, PNG, WebP · до 10 МБ каждое. Новые файлы будут загружены при сохранении товара.</p></div>
    <div className="manage-savebar"><button className="button button--gold" type="submit" disabled={saving||!catalogs.length}>{saving?'Сохраняем и загружаем фото...':form.is_published?'Сохранить и опубликовать':'Сохранить черновик'}</button><button type="button" className="button button--outline" onClick={()=>setPreviewOpen(true)}>Посмотреть перед публикацией</button>{original?.is_published&&<Link to={`/product/${id}`} target="_blank" rel="noopener noreferrer" className="manage-link">Открыть опубликованный товар ↗</Link>}</div></fieldset></form>
    {previewOpen&&<div className="manage-preview-overlay" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setPreviewOpen(false);}}><div className="manage-preview-window" role="dialog" aria-modal="true" aria-label="Предпросмотр карточки товара"><div className="manage-preview-toolbar"><span>✧ Как увидит покупатель</span><button type="button" onClick={()=>setPreviewOpen(false)} aria-label="Закрыть предпросмотр">Закрыть ×</button></div><div className="catalog-theme"><div className="sky"/><SiteHeader/><div className="product-page shell"><div className="breadcrumbs breadcrumbs--product"><span>Главная</span><span>/</span><span>Каталог</span><span>/</span><span>{preview.name}</span></div><ProductShowcase product={preview} preview/></div><SiteFooter/></div></div></div>}
  </section>;
}
