import { request } from './client';
import { normalizeCategory, normalizeProduct } from '../utils/format';

export async function getCatalogs({signal}={}) {
  const data = await request('/api/catalog/',{signal,cache:'no-store'});
  return data.map(row=>({id:row.id,name:row.name,category:row.code}))
    .filter(row=>['cards','accessories'].includes(row.category));
}
export async function getCards(catalogId,{signal}={}) {
  return request('/api/catalog/'+encodeURIComponent(catalogId),{signal,cache:'no-store'});
}
export async function getProducts(category='all',{signal}={}) {
  const catalogs=await getCatalogs({signal});
  const key=normalizeCategory(category);
  const selected=key==='all'?catalogs:catalogs.filter(c=>c.category===key);
  const lists=await Promise.all(selected.map(async catalog=>
    (await getCards(catalog.id,{signal})).map(row=>normalizeProduct(row,catalog)).filter(Boolean)));
  return lists.flat();
}
export async function getProduct(productId,{signal}={}) {
  try {
    return normalizeProduct(await request('/api/catalog/products/'+encodeURIComponent(productId)+'/',{signal,cache:'no-store'}));
  } catch(error) {
    if(error.status===404) return null;
    throw error;
  }
}
