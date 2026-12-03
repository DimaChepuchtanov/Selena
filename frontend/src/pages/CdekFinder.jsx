import {useEffect,useState} from 'react';
import {searchCities,searchPoints} from '../api/profile';

export function CdekFinder({owner,values,onSelect,disabled=false}){
 const [query,setQuery]=useState(values.city||''),[cities,setCities]=useState([]),[points,setPoints]=useState([]),[cityCode,setCityCode]=useState(values.city_code||''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 useEffect(()=>{setCityCode(values.city_code||'');setPoints([]);},[values.city_code]);
 async function search(){setBusy(true);setError('');setCities([]);setPoints([]);try{const result=await searchCities(owner,query);setCities(result.results);if(!result.results.length)setError('Город не найден. Можно заполнить данные вручную.');}catch(e){setError(e.message+' Можно заполнить данные вручную.');}finally{setBusy(false);}}
 async function choose(code){const city=cities.find(c=>c.code===code);if(!city)return;setCityCode(code);setPoints([]);onSelect({city:city.city,region:city.region,city_code:city.code,delivery_point:'',point_address:''});}
 async function loadPoints(){setBusy(true);setError('');try{const result=await searchPoints(owner,cityCode);setPoints(result.results);if(!result.results.length)setError('ПВЗ не найдены.');}catch(e){setError(e.message+' Можно ввести код вручную.');}finally{setBusy(false);}}
 return <div className="delivery-finder"><h3>Поиск по справочнику СДЭК</h3><label className="profile-field">Название города<input value={query} maxLength={100} disabled={disabled||busy} onChange={e=>{setQuery(e.target.value);setCities([]);setPoints([]);setCityCode('');}}/></label><button type="button" className="button button--outline" disabled={disabled||busy||query.trim().length<2} onClick={search}>Найти город</button>
 {cities.length>0&&<label className="profile-field">Город из справочника<select disabled={disabled||busy} value={cityCode} onChange={e=>choose(e.target.value)}><option value="">Выберите город</option>{cities.map(c=><option key={c.code} value={c.code}>{c.city} · {c.region}</option>)}</select></label>}
 {values.mode!=='courier'&&cityCode&&<><button type="button" className="button button--outline" disabled={disabled||busy} onClick={loadPoints}>Найти ПВЗ</button>{points.length>0&&<label className="profile-field">Пункт выдачи<select value={values.delivery_point||''} disabled={disabled||busy} onChange={e=>{const p=points.find(x=>x.code===e.target.value);if(p)onSelect({delivery_point:p.code,point_address:p.address.slice(0,250)});}}><option value="">Выберите пункт</option>{points.map(p=><option key={p.code} value={p.code}>{p.code} · {p.address||p.name}</option>)}</select></label>}</>}
 {values.point_address&&values.mode!=='courier'&&<p>{values.point_address}</p>}{error&&<p role="status" className="profile-hint">{error}</p>}</div>;
}
