import { ApiError, ensureCsrfToken } from './client';

const BASE = '/api/manage';

async function call(path, { method = 'GET', payload, signal } = {}) {
  const headers = { Accept: 'application/json' };
  if (method !== 'GET') {
    headers['X-CSRFToken'] = await ensureCsrfToken();
    if (!(payload instanceof FormData)) headers['Content-Type'] = 'application/json';
  }
  const response = await fetch(`${BASE}${path}`, {
    method, headers, signal, credentials: 'same-origin',
    ...(payload === undefined ? {} : {body: payload instanceof FormData ? payload : JSON.stringify(payload)}),
  });
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) window.dispatchEvent(new Event('selena:session-check'));
    const data = await response.json().catch(() => null);
    const msg = data?.detail || Object.entries(data || {}).map(([k,v])=>`${k}: ${Array.isArray(v)?v.join(', '):v}`).join('; ');
    throw new ApiError(msg || `Ошибка API (${response.status})`, response.status);
  }
  if (response.status === 204) return null;
  return response.json();
}

export const adminApi = {
  me: () => call('/me/'),
  orders: () => call('/orders/'),
  shipment: (id,payload)=>call('/orders/'+encodeURIComponent(id)+'/shipment/',{method:'POST',payload}),
  paymentSettings: () => call('/orders/payment-settings/'),
  savePaymentSettings: details => call('/orders/payment-settings/',{method:'PUT',payload:{details}}),
  conversations: () => call('/orders/conversations/'),
  conversation: id => call('/orders/conversations/'+id+'/'),
  sendMessage: (id,text) => call('/orders/conversations/'+id+'/',{method:'POST',payload:{text}}),
  updateOrder: (id,payload) => call('/orders/'+encodeURIComponent(id)+'/',{method:'PATCH',payload}),
  catalogs: () => call('/catalogs/'),
  products: () => call('/products/'),
  product: (id) => call(`/products/${encodeURIComponent(id)}/`),
  createProduct: (values) => call('/products/', {method:'POST',payload:values}),
  updateProduct: (id,values) => call(`/products/${encodeURIComponent(id)}/`, {method:'PATCH',payload:values}),
  deleteProduct: (id) => call(`/products/${encodeURIComponent(id)}/`, {method:'DELETE'}),
  upload: (id,file) => {
    const data = new FormData();
    data.append('image', file, file.name);
    return call(`/products/${encodeURIComponent(id)}/images/`, {method:'POST',payload:data});
  },
  setCover: (id,photoId) => call(`/products/${encodeURIComponent(id)}/images/${photoId}/`, {method:'PATCH',payload:{is_primary:true}}),
  deletePhoto: (id,photoId) => call(`/products/${encodeURIComponent(id)}/images/${photoId}/`, {method:'DELETE'}),
};
